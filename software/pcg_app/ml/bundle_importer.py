"""AuscultaForge Research AI Private Bundle Importer & Integrity Guard.

Verifies and imports the offline M11B research model archive from an authorized
local directory into a local bundle storage path outside the Git repository.
Rejects tampered archives, unsafe paths, symlinks, unexpected/missing files,
and invalid contracts before any model weights are loaded.
"""
from __future__ import annotations

import hashlib
import json
import os
import posixpath
import shutil
import uuid
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

BUNDLE_VERSION_V1 = "auscultaforge-research-2026-12-08-v1"
EXPECTED_ZIP_BYTES_V1 = 347844309
EXPECTED_ZIP_SHA256_V1 = "e05e43c68c3d80730ada0af85b87c3c427acc6a282d7ab678f803f43cf13a1f5"
EXPECTED_MANIFEST_SHA256_V1 = "14d69d4b4400fd786d4f5392a574f18728f46823b156db1b622416133b096bfd"

EXPECTED_FILE_SET_V1: frozenset[str] = frozenset(
    {
        "MANIFEST.json",
        "MODEL_CONTRACT.json",
        "README.md",
        "ast_encoder/config.json",
        "ast_encoder/model.safetensors",
        "ast_encoder/preprocessor_config.json",
        "ast_head.safetensors",
        "heartclean_cpu.pt",
        "heartqc_cpu.pt",
        "heartseg_tcn_cpu.pt",
        "synthetic_2khz_bag.npy",
        "synthetic_expected.json",
    }
)


class BundleVerificationError(ValueError):
    """Raised when bundle archive or extracted files fail integrity verification."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class BundleVerificationReport:
    verified: bool
    bundle_version: str
    bundle_dir: str
    zip_path: str | None
    zip_bytes: int | None
    zip_sha256: str | None
    manifest_sha256: str
    file_count: int
    contract: dict[str, Any]
    files: dict[str, dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_BUNDLE_VERIFY_CACHE: dict[str, tuple[tuple[tuple[str, int, int], ...], BundleVerificationReport]] = {}


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1048576):
            h.update(chunk)
    return h.hexdigest()


def default_bundle_root() -> Path:
    env_root = os.environ.get("AUSCULTAFORGE_RESEARCH_AI_BUNDLE_ROOT")
    if env_root:
        return Path(env_root)
    artifacts_root = Path(r"C:\Dev\AuscultaForge_Artifacts\bundles")
    if artifacts_root.parent.exists():
        return artifacts_root
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "AuscultaForge" / "research_models"
    return Path.home() / ".auscultaforge" / "research_models"


def default_bundle_dir() -> Path:
    env_dir = os.environ.get("AUSCULTAFORGE_RESEARCH_AI_BUNDLE_DIR")
    if env_dir:
        return Path(env_dir)
    primary = default_bundle_root() / BUNDLE_VERSION_V1
    if primary.exists():
        return primary
    repo_local = Path(__file__).resolve().parents[3] / "research_models" / "v1"
    if (repo_local / "MANIFEST.json").is_file():
        return repo_local
    return primary


def _validate_rel_posix_path(raw_name: str) -> str:
    if not raw_name or "\x00" in raw_name:
        raise BundleVerificationError("UNSAFE_ARCHIVE_PATH", f"Invalid archive entry name: {raw_name!r}")
    normalized = raw_name.replace("\\", "/")
    if normalized.startswith("/") or (len(normalized) >= 2 and normalized[1] == ":"):
        raise BundleVerificationError("UNSAFE_ARCHIVE_PATH", f"Absolute archive path rejected: {raw_name!r}")
    parts = normalized.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise BundleVerificationError("UNSAFE_ARCHIVE_PATH", f"Unsafe archive path traversal rejected: {raw_name!r}")
    clean = posixpath.normpath(normalized)
    if clean.startswith("../") or clean == "..":
        raise BundleVerificationError("UNSAFE_ARCHIVE_PATH", f"Normalized traversal rejected: {raw_name!r}")
    return clean


def _is_zip_symlink(info: zipfile.ZipInfo) -> bool:
    unix_mode = (info.external_attr >> 16) & 0o170000
    return unix_mode == 0o120000


def _validate_contract(contract_path: Path, expected_bundle_version: str) -> dict[str, Any]:
    try:
        contract = json.loads(contract_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise BundleVerificationError("INVALID_CONTRACT", f"Failed to parse MODEL_CONTRACT.json: {exc}") from exc
    if not isinstance(contract, dict):
        raise BundleVerificationError("INVALID_CONTRACT", "MODEL_CONTRACT.json must be a JSON object.")
    if contract.get("research_only") is not True:
        raise BundleVerificationError("INVALID_CONTRACT", "MODEL_CONTRACT.json must declare research_only=true.")
    if contract.get("test_evaluated") is not False:
        raise BundleVerificationError("INVALID_CONTRACT", "MODEL_CONTRACT.json must declare test_evaluated=false.")
    if contract.get("bundle_version") != expected_bundle_version:
        raise BundleVerificationError(
            "INVALID_CONTRACT",
            f"Unexpected bundle_version {contract.get('bundle_version')!r}; expected {expected_bundle_version!r}.",
        )
    return contract


def _verify_extracted_tree(
    bundle_dir: Path,
    *,
    expected_manifest_sha256: str,
    expected_files: frozenset[str],
    expected_bundle_version: str,
) -> tuple[str, dict[str, Any], dict[str, dict[str, Any]]]:
    if not bundle_dir.is_dir():
        raise BundleVerificationError("MISSING_ARCHIVE", f"Bundle directory does not exist: {bundle_dir}")

    # Reject symlinks and collect actual relative POSIX paths
    found_files: set[str] = set()
    for root, dirs, files in os.walk(bundle_dir, followlinks=False):
        root_path = Path(root)
        for d in dirs:
            dp = root_path / d
            if dp.is_symlink():
                raise BundleVerificationError("SYMLINK_REJECTED", f"Symlink directory rejected in bundle: {dp}")
        for fname in files:
            fp = root_path / fname
            if fp.is_symlink():
                raise BundleVerificationError("SYMLINK_REJECTED", f"Symlink file rejected in bundle: {fp}")
            rel = fp.relative_to(bundle_dir).as_posix()
            found_files.add(rel)

    if found_files != set(expected_files):
        missing = sorted(set(expected_files) - found_files)
        unexpected = sorted(found_files - set(expected_files))
        raise BundleVerificationError(
            "UNEXPECTED_OR_MISSING_FILES",
            f"Bundle file set mismatch. Missing={missing}, Unexpected={unexpected}",
        )

    manifest_path = bundle_dir / "MANIFEST.json"
    manifest_sha = compute_sha256(manifest_path)
    if manifest_sha.lower() != expected_manifest_sha256.lower():
        raise BundleVerificationError(
            "MANIFEST_HASH_MISMATCH",
            f"MANIFEST.json SHA-256 mismatch: got {manifest_sha}, expected {expected_manifest_sha256}",
        )

    try:
        manifest_obj = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise BundleVerificationError("INVALID_CONTRACT", f"Failed to parse MANIFEST.json: {exc}") from exc

    manifest_files = manifest_obj.get("files")
    if not isinstance(manifest_files, dict) or manifest_obj.get("research_only") is not True:
        raise BundleVerificationError("INVALID_CONTRACT", "MANIFEST.json missing valid 'files' map or research_only=true.")

    expected_manifest_entries = set(expected_files) - {"MANIFEST.json"}
    if set(manifest_files.keys()) != expected_manifest_entries:
        raise BundleVerificationError(
            "UNEXPECTED_OR_MISSING_FILES",
            "MANIFEST.json entry keys do not match expected bundle files.",
        )

    verified_files: dict[str, dict[str, Any]] = {}
    for rel_name, meta in sorted(manifest_files.items()):
        fp = (bundle_dir / rel_name).resolve()
        if not fp.is_relative_to(bundle_dir.resolve()):
            raise BundleVerificationError("UNSAFE_ARCHIVE_PATH", f"Resolved path escaped bundle root: {rel_name}")
        actual_bytes = fp.stat().st_size
        expected_bytes = meta.get("bytes")
        expected_sha = str(meta.get("sha256", "")).lower()
        if actual_bytes != expected_bytes:
            raise BundleVerificationError(
                "FILE_HASH_MISMATCH",
                f"Byte size mismatch for {rel_name}: got {actual_bytes}, expected {expected_bytes}",
            )
        actual_sha = compute_sha256(fp).lower()
        if actual_sha != expected_sha:
            raise BundleVerificationError(
                "FILE_HASH_MISMATCH",
                f"SHA-256 mismatch for {rel_name}: got {actual_sha}, expected {expected_sha}",
            )
        verified_files[rel_name] = {"bytes": actual_bytes, "sha256": actual_sha}

    contract = _validate_contract(bundle_dir / "MODEL_CONTRACT.json", expected_bundle_version)
    return manifest_sha, contract, verified_files


def verify_installed_bundle(
    bundle_dir: Path | str | None = None,
    *,
    expected_manifest_sha256: str = EXPECTED_MANIFEST_SHA256_V1,
    expected_files: frozenset[str] = EXPECTED_FILE_SET_V1,
    expected_bundle_version: str = BUNDLE_VERSION_V1,
    force_rehash: bool = False,
) -> BundleVerificationReport:
    """Verify an already-extracted local bundle directory before loading models."""
    resolved_dir = Path(bundle_dir) if bundle_dir is not None else default_bundle_dir()
    cache_key = f"{resolved_dir.resolve()}|{expected_manifest_sha256}|{expected_bundle_version}"
    if not force_rehash and resolved_dir.is_dir():
        try:
            sig = tuple(
                (rel, (resolved_dir / rel).stat().st_size, (resolved_dir / rel).stat().st_mtime_ns)
                for rel in sorted(expected_files)
            )
            cached = _BUNDLE_VERIFY_CACHE.get(cache_key)
            if cached is not None and cached[0] == sig:
                return cached[1]
        except OSError:
            pass

    manifest_sha, contract, verified_files = _verify_extracted_tree(
        resolved_dir,
        expected_manifest_sha256=expected_manifest_sha256,
        expected_files=expected_files,
        expected_bundle_version=expected_bundle_version,
    )
    report = BundleVerificationReport(
        verified=True,
        bundle_version=expected_bundle_version,
        bundle_dir=str(resolved_dir.resolve()),
        zip_path=None,
        zip_bytes=None,
        zip_sha256=None,
        manifest_sha256=manifest_sha,
        file_count=len(verified_files) + 1,
        contract=contract,
        files=verified_files,
    )
    try:
        sig = tuple(
            (rel, (resolved_dir / rel).stat().st_size, (resolved_dir / rel).stat().st_mtime_ns)
            for rel in sorted(expected_files)
        )
        _BUNDLE_VERIFY_CACHE[cache_key] = (sig, report)
    except OSError:
        pass
    return report


def import_verified_bundle(
    zip_path: Path | str,
    target_root: Path | str | None = None,
    *,
    expected_zip_sha256: str = EXPECTED_ZIP_SHA256_V1,
    expected_zip_bytes: int = EXPECTED_ZIP_BYTES_V1,
    expected_manifest_sha256: str = EXPECTED_MANIFEST_SHA256_V1,
    expected_files: frozenset[str] = EXPECTED_FILE_SET_V1,
    expected_bundle_version: str = BUNDLE_VERSION_V1,
) -> BundleVerificationReport:
    """Verify archive hash/size/entries and extract atomically into target_root/bundle_version."""
    src_zip = Path(zip_path)
    if not src_zip.is_file() or src_zip.is_symlink():
        raise BundleVerificationError("MISSING_ARCHIVE", f"Model bundle archive not found: {src_zip}")

    zip_bytes = src_zip.stat().st_size
    if zip_bytes != expected_zip_bytes:
        raise BundleVerificationError(
            "ZIP_SIZE_MISMATCH",
            f"Archive byte size mismatch: got {zip_bytes}, expected {expected_zip_bytes}",
        )

    zip_sha256 = compute_sha256(src_zip).lower()
    if zip_sha256 != expected_zip_sha256.lower():
        raise BundleVerificationError(
            "ZIP_HASH_MISMATCH",
            f"Archive SHA-256 mismatch: got {zip_sha256}, expected {expected_zip_sha256}",
        )

    dest_root = Path(target_root) if target_root is not None else default_bundle_root()
    dest_root.mkdir(parents=True, exist_ok=True)
    staging_dir = (dest_root / f".staging_{expected_bundle_version}_{uuid.uuid4().hex[:8]}").resolve()
    final_dir = (dest_root / expected_bundle_version).resolve()

    try:
        with zipfile.ZipFile(src_zip, "r") as zf:
            infos = zf.infolist()
            seen_entries: dict[str, zipfile.ZipInfo] = {}
            for info in infos:
                if _is_zip_symlink(info):
                    raise BundleVerificationError("SYMLINK_REJECTED", f"Symlink entry rejected in archive: {info.filename!r}")
                if info.is_dir():
                    raise BundleVerificationError("UNSAFE_ARCHIVE_PATH", f"Unexpected directory entry in archive: {info.filename!r}")
                clean_rel = _validate_rel_posix_path(info.filename)
                if clean_rel in seen_entries:
                    raise BundleVerificationError("UNSAFE_ARCHIVE_PATH", f"Duplicate archive entry rejected: {clean_rel!r}")
                seen_entries[clean_rel] = info

            if set(seen_entries.keys()) != set(expected_files):
                missing = sorted(set(expected_files) - set(seen_entries.keys()))
                unexpected = sorted(set(seen_entries.keys()) - set(expected_files))
                raise BundleVerificationError(
                    "UNEXPECTED_OR_MISSING_FILES",
                    f"Archive entries mismatch. Missing={missing}, Unexpected={unexpected}",
                )

            staging_dir.mkdir(parents=True, exist_ok=False)
            for rel_name, info in seen_entries.items():
                target_file = (staging_dir / rel_name).resolve()
                if not target_file.is_relative_to(staging_dir):
                    raise BundleVerificationError("UNSAFE_ARCHIVE_PATH", f"Extraction path escaped staging dir: {rel_name}")
                target_file.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as src_stream, open(target_file, "wb") as dst_stream:
                    shutil.copyfileobj(src_stream, dst_stream, length=1048576)

        manifest_sha, contract, verified_files = _verify_extracted_tree(
            staging_dir,
            expected_manifest_sha256=expected_manifest_sha256,
            expected_files=expected_files,
            expected_bundle_version=expected_bundle_version,
        )

        backup_dir: Path | None = None
        if final_dir.exists():
            backup_dir = (dest_root / f".backup_{expected_bundle_version}_{uuid.uuid4().hex[:8]}").resolve()
            os.replace(final_dir, backup_dir)
        try:
            os.replace(staging_dir, final_dir)
        except Exception:
            if backup_dir is not None and backup_dir.exists() and not final_dir.exists():
                os.replace(backup_dir, final_dir)
            raise
        if backup_dir is not None and backup_dir.exists():
            shutil.rmtree(backup_dir, ignore_errors=True)

        return BundleVerificationReport(
            verified=True,
            bundle_version=expected_bundle_version,
            bundle_dir=str(final_dir),
            zip_path=str(src_zip.resolve()),
            zip_bytes=zip_bytes,
            zip_sha256=zip_sha256,
            manifest_sha256=manifest_sha,
            file_count=len(verified_files) + 1,
            contract=contract,
            files=verified_files,
        )
    finally:
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)
