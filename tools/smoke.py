"""Generate and compile disposable samples without using game or private files."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .catalog import emit, record, render_panel

PROJECT = """\
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net8.0</TargetFramework>
    <LangVersion>9</LangVersion>
    <TreatWarningsAsErrors>true</TreatWarningsAsErrors>
    <EnableDefaultCompileItems>false</EnableDefaultCompileItems>
  </PropertyGroup>
  <ItemGroup>
    <Compile Include="Catalog.cs" />
    <Compile Include="Compatibility.cs" />
    <Compile Include="CompatibilityTests.cs" />
  </ItemGroup>
</Project>
"""


def generate(stage):
    row = {"id": "1", "source": "<b>{0}</b>", "context": []}
    entry = record(row, "<b>sample {0}</b>", "draft")
    emit({"Example": {"demo": row}}, {"Example": {"demo": entry}}, stage / "Catalog.cs")
    labels = {f"label{i}": f"sample-{i}" for i in range(20)}
    template = Path("src/PanelText.cs").read_text()
    (stage / "PanelText.cs").write_text(render_panel(template, labels))


def compile_generated():
    with tempfile.TemporaryDirectory() as directory:
        stage = Path(directory)
        generate(stage)
        sys.stdout.flush()
        for path in ("src/Compatibility.cs", "tests/CompatibilityTests.cs"):
            shutil.copyfile(path, stage / Path(path).name)
        project = stage / "Smoke.csproj"
        project.write_text(PROJECT, encoding="utf-8")
        subprocess.run(
            ["dotnet", "build", project, "--nologo", "--source", stage], check=True
        )
        subprocess.run(
            ["dotnet", "run", "--project", project, "--no-build", "--no-restore"],
            check=True,
        )


if __name__ == "__main__":
    if sys.argv[1:] == ["--compile"]:
        from .build import run_cli

        try:
            run_cli(compile_generated)
        except subprocess.CalledProcessError as error:
            raise SystemExit(
                error.returncode if error.returncode > 0 else 128 - error.returncode
            ) from error
        except FileNotFoundError as error:
            if error.filename != "dotnet":
                raise
            print(error, file=sys.stderr)
            raise SystemExit(127) from error
    else:
        generate(Path(sys.argv[1]))
