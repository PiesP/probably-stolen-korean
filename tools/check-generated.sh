#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
python3 -B -m tools.smoke "$stage"
cp src/Compatibility.cs tests/CompatibilityTests.cs "$stage/"
cat >"$stage/Smoke.csproj" <<'XML'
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
XML
dotnet build "$stage/Smoke.csproj" --nologo --source "$stage"
dotnet run --project "$stage/Smoke.csproj" --no-build --no-restore
