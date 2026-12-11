"""
Read-only MongoDB to Neon/PostgreSQL migration utility.

The source MongoDB database is only read. Run the Alembic migration before this script.
Optional dependency: pip install "pymongo>=4,<5"
"""

import asyncio
import json
import os
import uuid
from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlsplit, urlunsplit

import asyncpg
from pymongo import MongoClient


UUID_NAMESPACE = uuid.UUID("7d9f3eb8-1a9a-4df3-b744-9818dce8e0ed")


def stable_uuid(value: object) -> uuid.UUID:
    return uuid.uuid5(UUID_NAMESPACE, str(value))


def json_safe(value):
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if hasattr(value, "binary"):
        return str(value)
    if isinstance(value, object) and value.__class__.__name__ == "ObjectId":
        return str(value)
    return value


def normalize_asyncpg_url(url: str) -> str:
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    elif url.startswith("postgresql+asyncpg://"):
        url = url.replace("postgresql+asyncpg://", "postgresql://", 1)
    parsed = urlsplit(url)
    query = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if key not in {"sslmode", "ssl"}
    ]
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(query), parsed.fragment))


def require_mongo_database(client: MongoClient, db_name: str):
    return client[db_name]


async def main():
    mongo_uri = os.environ.get("MONGO_URI")
    mongo_db_name = os.environ.get("MONGO_DB_NAME", "insurance-premium")
    database_url = os.environ.get("DATABASE_URL")
    if not mongo_uri:
        raise RuntimeError("MONGO_URI is required for the migration source")
    if not database_url:
        raise RuntimeError("DATABASE_URL is required for the Neon/PostgreSQL destination")

    source = require_mongo_database(MongoClient(mongo_uri), mongo_db_name)
    target = await asyncpg.connect(normalize_asyncpg_url(database_url), ssl="require")
    report = {
        "source_database": mongo_db_name,
        "collections": {},
        "errors": [],
        "destination": urlparse(normalize_asyncpg_url(database_url)).hostname,
    }

    try:
        user_id_map = {}
        users = list(source.users.find({}))
        report["collections"]["users"] = {"source": len(users), "migrated": 0, "skipped": 0}
        for document in users:
            try:
                old_id = str(document["_id"])
                new_id = stable_uuid(old_id)
                email = str(document["email"]).strip().lower()
                hashed_password = document.get("hashed_password") or document.get("password")
                if not hashed_password:
                    raise ValueError("missing password hash")
                await target.execute(
                    """
                    INSERT INTO users (
                        id, full_name, email, phone, hashed_password, role, username,
                        avatar_url, is_active, is_blocked, is_verified, prediction_count,
                        created_at, updated_at, last_login
                    ) VALUES (
                        $1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15
                    )
                    ON CONFLICT (email) DO UPDATE SET
                        full_name = EXCLUDED.full_name,
                        phone = EXCLUDED.phone,
                        role = EXCLUDED.role
                    RETURNING id
                    """,
                    new_id,
                    str(document.get("full_name") or document.get("name") or ""),
                    email,
                    document.get("phone"),
                    str(hashed_password),
                    str(document.get("role") or "user"),
                    document.get("username"),
                    document.get("avatar_url"),
                    bool(document.get("is_active", True)),
                    bool(document.get("is_blocked", False)),
                    bool(document.get("is_verified", False)),
                    int(document.get("prediction_count", 0)),
                    document.get("created_at") if isinstance(document.get("created_at"), datetime) else datetime.utcnow(),
                    document.get("updated_at") if isinstance(document.get("updated_at"), datetime) else datetime.utcnow(),
                    document.get("last_login") if isinstance(document.get("last_login"), datetime) else None,
                )
                user_id_map[old_id] = new_id
                report["collections"]["users"]["migrated"] += 1
            except Exception as exc:
                report["collections"]["users"]["skipped"] += 1
                report["errors"].append({"collection": "users", "source_id": str(document.get("_id")), "error": str(exc)})

        predictions = list(source.predictions.find({}))
        report["collections"]["predictions"] = {"source": len(predictions), "migrated": 0, "skipped": 0}
        for document in predictions:
            try:
                old_user_id = str(document.get("user_id")) if document.get("user_id") is not None else None
                new_user_id = user_id_map.get(old_user_id)
                input_data = json_safe(document.get("input") or {})
                result_data = json_safe(document.get("result") or {})
                result_inner = document.get("result") or {}
                await target.execute(
                    """
                    INSERT INTO predictions (
                        id, user_id, age, sex, bmi, children, smoker, region,
                        insurance_type, input, result, predicted_premium, risk_score, created_at
                    ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10::jsonb,$11::jsonb,$12,$13,$14)
                    """,
                    stable_uuid(str(document["_id"])),
                    new_user_id,
                    input_data.get("age"),
                    input_data.get("sex"),
                    input_data.get("bmi"),
                    input_data.get("children"),
                    input_data.get("smoker"),
                    input_data.get("region"),
                    input_data.get("insurance_type"),
                    json.dumps(input_data),
                    json.dumps(result_data),
                    float(result_inner.get("predicted_premium", 0)) if result_inner.get("predicted_premium") is not None else None,
                    int(result_inner.get("risk_score", 0)) if result_inner.get("risk_score") is not None else None,
                    document.get("created_at") if isinstance(document.get("created_at"), datetime) else datetime.utcnow(),
                )
                report["collections"]["predictions"]["migrated"] += 1
            except Exception as exc:
                report["collections"]["predictions"]["skipped"] += 1
                report["errors"].append({"collection": "predictions", "source_id": str(document.get("_id")), "error": str(exc)})

        for collection_name, table_name in (
            ("blogs", "blogs"),
            ("contacts", "contacts"),
            ("activity_logs", "activity_logs"),
        ):
            documents = list(source[collection_name].find({}))
            report["collections"][collection_name] = {"source": len(documents), "migrated": 0, "skipped": 0}
            for document in documents:
                try:
                    created_at = document.get("created_at") if isinstance(document.get("created_at"), datetime) else datetime.utcnow()
                    if table_name == "blogs":
                        await target.execute(
                            """
                            INSERT INTO blogs (id,title,description,content,image,created_at,updated_at)
                            VALUES ($1,$2,$3,$4,$5,$6,$7)
                            """,
                            stable_uuid(str(document["_id"])),
                            str(document["title"]),
                            document.get("description"),
                            str(document["content"]),
                            document.get("image"),
                            created_at,
                            document.get("updated_at") if isinstance(document.get("updated_at"), datetime) else created_at,
                        )
                    elif table_name == "contacts":
                        await target.execute(
                            """
                            INSERT INTO contacts (id,name,email,subject,message,status,created_at)
                            VALUES ($1,$2,$3,$4,$5,$6,$7)
                            """,
                            stable_uuid(str(document["_id"])),
                            str(document["name"]),
                            str(document["email"]),
                            str(document["subject"]),
                            str(document["message"]),
                            str(document.get("status") or "pending"),
                            created_at,
                        )
                    else:
                        await target.execute(
                            """
                            INSERT INTO activity_logs (id,user_email,action,role,created_at)
                            VALUES ($1,$2,$3,$4,$5)
                            """,
                            stable_uuid(str(document["_id"])),
                            str(document["user_email"]),
                            str(document["action"]),
                            str(document.get("role") or "user"),
                            created_at,
                        )
                    report["collections"][collection_name]["migrated"] += 1
                except Exception as exc:
                    report["collections"][collection_name]["skipped"] += 1
                    report["errors"].append({"collection": collection_name, "source_id": str(document.get("_id")), "error": str(exc)})
    finally:
        await target.close()
        source.client.close()

    report_path = Path("mongo_to_neon_report.json")
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Migration report: {report_path.resolve()}")


if __name__ == "__main__":
    asyncio.run(main())
