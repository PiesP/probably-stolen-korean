"""Inspect release files without loading the managed assembly."""

import base64
import binascii
import re
import struct

MOD = "ProbablyStolenKorean"
DLL_PATH = f"{MOD}/{MOD}.dll"
RELEASE_FILES = {DLL_PATH, f"{MOD}/manifest.xml", "README.ko.txt"}
# Match complete headers where a format uses a short, human-readable marker.
ASSET_HEADER = re.compile(
    rb"Unity(?:FS|Raw|Web)\0"
    rb"|PK(?:\x03\x04|\x05\x06|\x07\x08)"
    rb"|7z\xbc\xaf\x27\x1c"
    rb"|\x1f\x8b\x08[\x00-\x1f].{4}[\x00\x02\x04][\x00-\x0d\xff]"
    rb"|\x89PNG\r\n\x1a\n"
    rb"|\xff\xd8\xff(?:\xe0..JFIF\0|\xe1..Exif\0\0|\xdb\x00[\x43\x84])"
    rb"|GIF8[79]a(?:.[\x00-\x1f]){2}"
    rb"|BM.{4}\0{4}.{4}[\x0c\x28\x34\x38\x6c\x7c]\0{3}"
    rb"|DDS \x7c\0{3}"
    rb"|RIFF.{4}(?:WAVE|WEBP|AVI )"
    rb"|OTTO\0|OggS\0|fLaC[\x00\x80]\0\0\x22"
    rb"|ID3[\x02-\x04][\x00-\x7f][\x00-\xf0][\x00-\x7f]{4}"
    rb"|wOF[2F](?:\x00\x01\x00\x00|OTTO|ttcf)"
    rb"|ttcf\x00[\x01\x02]\0\0"
    rb"|(?:\x00\x01\x00\x00|OTTO)\x00[\x01-\x80].{6}"
    rb"(?:BASE|CFF |COLR|DSIG|FFTM|GDEF|GPOS|GSUB|OS/2|cmap|head)",
    re.DOTALL,
)
ENCODED_TOKEN = re.compile(rb"[A-Za-z0-9+/_-]{24,}={0,2}")
UTF16_TOKEN = re.compile(rb"(?:[A-Za-z0-9+/_-]\0){24,}(?:=\0){0,2}")
NON_TEXT = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _encoded_asset(data, pattern, width):
    # Content fingerprints and ordinary long words are valid text. Decode a
    # prefix and only flag tokens that start with a recognized file header.
    for match in pattern.finditer(data):
        prefix = data[
            match.start() : min(match.end(), match.start() + 64 * width) : width
        ]
        if re.fullmatch(rb"[0-9a-fA-F]+", prefix) and ASSET_HEADER.match(
            binascii.unhexlify(prefix[: len(prefix) // 2 * 2])
        ):
            return True
        prefix = prefix[: len(prefix) // 4 * 4]
        try:
            if ASSET_HEADER.match(
                base64.b64decode(prefix, altchars=b"-_", validate=True)
            ):
                return True
        except binascii.Error:
            continue
    return False


def encoded_text_asset(data):
    if _encoded_asset(data, ENCODED_TOKEN, 1):
        return True
    # Also inspect line-wrapped literals, keeping prose outside the token.
    for match in re.finditer(rb"(?m)^[ \t]*([A-Za-z0-9+/_-]{8,})[ \t]*\r?$", data):
        if _encoded_asset(
            b"".join(data[match.start() : match.end() + 96].split()), ENCODED_TOKEN, 1
        ):
            return True
    return False


def managed_metadata(data):
    """Read CLR metadata and reject unexpected sections and resources."""

    def unpack(fmt, offset):
        return struct.unpack_from("<" + fmt, data, offset)

    def require(condition, message="Invalid managed mod assembly"):
        if not condition:
            raise ValueError(message)

    try:
        require(data.startswith(b"MZ"))
        (pe,) = unpack("I", 0x3C)
        require(data[pe : pe + 4] == b"PE\0\0")
        (section_count,) = unpack("H", pe + 6)
        (optional_size,) = unpack("H", pe + 20)
        header = pe + 24
        (magic,) = unpack("H", header)
        directory_offset = {0x10B: 96, 0x20B: 112}.get(magic)
        require(directory_offset and optional_size >= directory_offset + 15 * 8)
        directories = header + directory_offset
        (directory_count,) = unpack("I", directories - 4)
        require(directory_count >= 15)

        sections = {}
        for index in range(section_count):
            offset = header + optional_size + index * 40
            name, _, address, size, start = unpack("8sIIII", offset)
            name = name.rstrip(b"\0")
            require(name not in sections and start + size <= len(data))
            sections[name] = address, start, size
        require(
            sections.keys() == {b".text", b".rsrc", b".reloc"},
            "Unexpected mod assembly sections",
        )
        require(
            max(start + size for _, start, size in sections.values()) == len(data),
            "Unexpected appended data in mod assembly",
        )

        def locate(section, address, size):
            base, start, limit = sections[section]
            delta = address - base
            require(0 <= delta and delta + size <= limit)
            return start + delta

        resource_rva, resource_size = unpack("II", directories + 2 * 8)
        resources = locate(b".rsrc", resource_rva, resource_size)
        _check_native_resource(data, resources, resource_rva, resource_size)
        _, resource_start, resource_limit = sections[b".rsrc"]
        require(
            resources == resource_start
            and not any(
                data[resources + resource_size : resource_start + resource_limit]
            ),
            "Unexpected native mod resource",
        )

        cli_rva, cli_size = unpack("II", directories + 14 * 8)
        require(cli_size >= 72)
        cli = locate(b".text", cli_rva, cli_size)
        (cli_header,) = unpack("I", cli)
        require(72 <= cli_header <= cli_size)
        metadata_rva, metadata_size = unpack("II", cli + 8)
        require(unpack("II", cli + 24) == (0, 0), "Embedded managed mod resource")
        start = locate(b".text", metadata_rva, metadata_size)
        metadata = data[start : start + metadata_size]
        require(metadata.startswith(b"BSJB"))
        require(
            all(
                marker in metadata
                for marker in (
                    b"\0ProbablyStolenKorean.dll\0",
                    b"\0PiesP.Korean\0",
                    b"\0ModEntry\0",
                )
            ),
            "Unexpected managed mod identity",
        )
        return metadata
    except struct.error as error:
        raise ValueError("Truncated mod assembly headers") from error


def _check_native_resource(data, start, rva, size):
    # Roslyn writes one RT_VERSION leaf. Check type, name, and language
    # directories so an additional resource below the root cannot pass.
    message = "Unexpected native mod resource"
    if size < 88:
        raise ValueError(message)
    for offset, expected_kind in ((0, 16), (24, 1), (48, None)):
        named, ids, kind, target = struct.unpack_from(
            "<HHII", data, start + offset + 12
        )
        child = offset + 24
        if offset < 48:
            child |= 0x80000000
        if (
            (named, ids, target) != (0, 1, child)
            or kind >> 16
            or (expected_kind is not None and kind != expected_kind)
        ):
            raise ValueError(message)

    version_rva, length, _, reserved = struct.unpack_from("<IIII", data, start + 72)
    version_key = "VS_VERSION_INFO\0".encode("utf-16-le")
    offset = start + 88
    if (
        reserved
        or version_rva != rva + 88
        or not 6 + len(version_key) <= length <= size - 88
        or struct.unpack_from("<H", data, offset)[0] != length
        or data[offset + 6 : offset + 6 + len(version_key)] != version_key
        or any(data[offset + length : start + size])
    ):
        raise ValueError(message)


def check_archive(package, size):
    # The packager uses ASCII paths in a seekable, non-ZIP64 stream.
    # Account for every local header, central record and the end record.
    expected = 22
    for item in package.infolist():
        if (
            item.extra
            or item.comment
            or item.flag_bits
            or item.orig_filename != item.filename
        ):
            raise ValueError("Unexpected archive data in member metadata")
        expected += (
            30 + 46 + 2 * len(item.filename.encode("ascii")) + item.compress_size
        )
    if package.comment or size != expected:
        raise ValueError("Unexpected archive data outside release members")


def check_assets(files):
    if files.keys() != RELEASE_FILES:
        raise ValueError("Unexpected release files")
    for name, data in files.items():
        if ASSET_HEADER.search(data):
            raise ValueError(f"Embedded asset signature in {name}")
        if name == DLL_PATH and (
            _encoded_asset(data, ENCODED_TOKEN, 1)
            or _encoded_asset(data, UTF16_TOKEN, 2)
        ):
            raise ValueError(f"Encoded asset in {name}")
        if name == DLL_PATH:
            managed_metadata(data)
            continue
        if encoded_text_asset(data):
            raise ValueError(f"Encoded asset in {name}")
        if NON_TEXT.search(data):
            raise ValueError(f"Unexpected binary data in {name}")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ValueError(f"Invalid release text in {name}") from error
