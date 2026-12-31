import json
import re
from hashlib import sha256
from io import BytesIO
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

import numpy as np
from django.conf import settings

from .models import StartupCompany

COMPANY_AXIS_FIELDS = ("structured_customer", "structured_problem", "structured_tech", "structured_bm")
SOURCE_PREFIX = {
    StartupCompany.Source.KDB_NEXTROUND: "KDB",
    StartupCompany.Source.YC_OSS: "YC",
}
SOURCE_URL = {
    StartupCompany.Source.KDB_NEXTROUND: "https://www.data.go.kr/data/15151738/fileData.do",
    StartupCompany.Source.YC_OSS: "https://yc-oss.github.io/api/companies/all.json",
}


def read_startup_bundle(bundle_path):
    path = Path(bundle_path)
    if path.is_dir():
        fixture_path = path / "startups.json"
        embedding_path = path / "company_embeddings.npz"
        if not fixture_path.is_file():
            raise ValueError("The directory must contain startups.json.")
        if not embedding_path.is_file():
            raise ValueError("company_embeddings.npz must be next to startups.json in the directory.")
        rows = json.loads(fixture_path.read_text(encoding="utf-8"))
        artifact_bytes = embedding_path.read_bytes()
    else:
        with ZipFile(path) as bundle:
            fixtures = [item for item in bundle.infolist() if PurePosixPath(item.filename).name == "startups.json"]
            if len(fixtures) != 1:
                raise ValueError("The ZIP must contain one startups.json.")
            embedding_name = str(PurePosixPath(fixtures[0].filename).with_name("company_embeddings.npz"))
            embedding_files = [item for item in bundle.infolist() if item.filename == embedding_name]
            if len(embedding_files) != 1:
                raise ValueError("company_embeddings.npz must be next to startups.json in the ZIP.")
            rows = json.loads(bundle.read(fixtures[0]))
            artifact_bytes = bundle.read(embedding_files[0])

    if not isinstance(rows, list) or not rows:
        raise ValueError("startups.json must contain a nonempty list of company records.")

    with np.load(BytesIO(artifact_bytes), allow_pickle=False) as archive:
        vectors = archive["embeddings"]
        source_ids = archive["source_ids"]
    if vectors.shape != (len(rows), 512) or vectors.dtype != np.float16:
        raise ValueError("Expected a 512-dimensional float16 vector for each company.")
    if not np.isfinite(vectors).all() or not (vectors != 0).any(axis=1).all():
        raise ValueError("Each embedding must be finite and nonzero.")
    if source_ids.shape != (len(rows),) or source_ids.dtype.kind != "U":
        raise ValueError("Expected one text source ID for each embedding row.")
    if len(set(source_ids.tolist())) != len(rows):
        raise ValueError("The embedding file contains duplicate source IDs.")

    artifact = sha256(artifact_bytes).hexdigest()
    companies = [_company_from_row(row, source_ids, artifact) for row in rows]
    if len({company.embedding_index for company in companies}) != len(rows):
        raise ValueError("The fixture contains duplicate embedding indices.")
    return companies, artifact, artifact_bytes


def _company_from_row(row, source_ids, artifact):
    if not isinstance(row, dict):
        raise ValueError("Every company record must be an object.")
    source = row.get("source_name")
    identifier = row.get("source_id")
    if not isinstance(source, str) or source not in SOURCE_PREFIX or not isinstance(identifier, str):
        raise ValueError("Every company must have a supported source and a text source ID.")
    prefix, _, external_id = identifier.partition(":")
    if prefix != SOURCE_PREFIX[source] or not external_id.strip():
        raise ValueError(f"Invalid source ID for {source}: {identifier}")

    index = row.get("embedding_index")
    if type(index) is not int or not 0 <= index < len(source_ids) or source_ids[index] != identifier:
        raise ValueError(f"Embedding index does not match source ID {identifier}.")

    name = row.get("company_name")
    description = row.get("description")
    if not isinstance(name, str) or not isinstance(description, str):
        raise ValueError(f"Company name and description must be text: {identifier}")
    tags = row.get("industry_tags", row.get("tags", []))
    if not isinstance(tags, list) or any(not isinstance(tag, str) for tag in tags):
        raise ValueError(f"Industry tags must be a text list: {identifier}")

    axes = {}
    for field in COMPANY_AXIS_FIELDS:
        value = row.get(field)
        if value is not None and not isinstance(value, str):
            raise ValueError(f"{field} must be text or null: {identifier}")
        axes[field] = (value or "").strip() or None

    company = StartupCompany(
        source_name=source,
        external_id=external_id,
        company_name=name.strip(),
        description=description.strip(),
        one_liner=row.get("one_liner") or description.split("\n", 1)[0][:300],
        summary_ko=row.get("summary_ko") or None,
        homepage_url=row.get("homepage_url") or row.get("website") or None,
        country=row.get("country") or ("KR" if source == StartupCompany.Source.KDB_NEXTROUND else ""),
        operating_status=row.get("operating_status") or StartupCompany.OperatingStatus.UNKNOWN,
        industry_tags=list(dict.fromkeys(tag for value in tags if (tag := value.strip()))),
        source_url=row.get("source_url") or SOURCE_URL[source],
        embedding_index=index,
        embedding_artifact=artifact,
        **axes,
    )
    company.full_clean(validate_unique=False, validate_constraints=False)
    return company


def store_embedding_artifact(artifact, data):
    directory = settings.EMBEDDINGS_DIR
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f"{artifact}.npz"
    if destination.exists():
        if sha256(destination.read_bytes()).hexdigest() != artifact:
            raise ValueError(f"Stored embedding artifact is corrupted: {destination.name}")
        return

    temporary = None
    try:
        with NamedTemporaryFile(dir=directory, suffix=".tmp", delete=False) as pending:
            temporary = Path(pending.name)
            pending.write(data)
        temporary.replace(destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


_EMBEDDING_MATRIX_CACHE = {}


def load_company_embedding(company):
    artifact = company.embedding_artifact
    index = company.embedding_index
    prefix = SOURCE_PREFIX.get(company.source_name)
    if prefix is None or index is None or not re.fullmatch(r"[a-f0-9]{64}", artifact):
        raise ValueError("The company has no embedding artifact.")

    with np.load(settings.EMBEDDINGS_DIR / f"{artifact}.npz", allow_pickle=False) as archive:
        source_ids = archive["source_ids"]
        if not 0 <= index < len(source_ids) or source_ids[index] != f"{prefix}:{company.external_id}":
            raise ValueError("The stored embedding row does not match this company.")
        return archive["embeddings"][index]


def load_embedding_matrix(artifact):
    """Load and cache the full (N, 512) float32 embedding matrix and source IDs for an artifact."""
    if not isinstance(artifact, str) or not re.fullmatch(r"[a-f0-9]{64}", artifact):
        raise ValueError("Invalid embedding artifact hash.")

    cache_key = (str(settings.EMBEDDINGS_DIR), artifact)
    cached = _EMBEDDING_MATRIX_CACHE.get(cache_key)
    if cached is not None:
        return cached

    artifact_path = Path(settings.EMBEDDINGS_DIR) / f"{artifact}.npz"
    if not artifact_path.is_file():
        raise FileNotFoundError(f"Embedding artifact not found: {artifact_path.name}")

    with np.load(artifact_path, allow_pickle=False) as archive:
        vectors = np.asarray(archive["embeddings"], dtype=np.float32)
        source_ids = [str(item) for item in archive["source_ids"].tolist()]

    if vectors.ndim != 2 or vectors.shape[1] != 512 or vectors.shape[0] != len(source_ids):
        raise ValueError("Stored embedding matrix shape does not match source IDs.")
    if not np.isfinite(vectors).all():
        raise ValueError("Stored embedding matrix contains non-finite values.")

    result = (vectors, source_ids)
    _EMBEDDING_MATRIX_CACHE[cache_key] = result
    return result
