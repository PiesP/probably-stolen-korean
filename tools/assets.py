"""Inspect release files without loading the managed assembly."""

import struct

MOD = "ProbablyStolenKorean"
DLL_PATH = f"{MOD}/{MOD}.dll"
RELEASE_FILES = {DLL_PATH, f"{MOD}/manifest.xml", "README.ko.txt"}
ASSET_SIGNATURES = (
    b"UnityFS\0",
    b"UnityRaw\0",
    b"UnityWeb\0",
    b"PK\x03\x04",
    b"\x89PNG\r\n\x1a\n",
    b"OggS\0",
    b"OTTO\0",
)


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
        require(resource_size >= 24)
        resources = locate(b".rsrc", resource_rva, resource_size)
        # Roslyn emits a native version record. Other resource types are unneeded.
        named, ids, kind = unpack("HHI", resources + 12)
        require((named, ids, kind) == (0, 1, 16), "Unexpected native mod resource")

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


def check_assets(files):
    if files.keys() != RELEASE_FILES:
        raise ValueError("Unexpected release files")
    for name, data in files.items():
        if any(signature in data for signature in ASSET_SIGNATURES):
            raise ValueError(f"Embedded asset signature in {name}")
    managed_metadata(files[DLL_PATH])
