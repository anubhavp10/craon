import os
import sqlite3
import json
from pathlib import Path
from contextlib import closing
from pymongo import MongoClient
from redis import Redis
from redis.exceptions import RedisError

ROOT = Path(os.getenv("MEDIA_DIR", "data"))
ROOT.mkdir(parents=True, exist_ok=True)
mongo = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=2500).spool if os.getenv("MONGO_URL") else None
cache = Redis.from_url(os.environ["REDIS_URL"], socket_timeout=1, socket_connect_timeout=1) if os.getenv("REDIS_URL") else None


def sql(query, args=()):
    with closing(sqlite3.connect(ROOT / "local.db", timeout=5)) as db:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS records (kind TEXT, id TEXT, body TEXT, PRIMARY KEY(kind,id))")
            return db.execute(query, args).fetchall()


def insert(kind, record):
    if mongo is not None:
        from pymongo.errors import DuplicateKeyError
        try:
            mongo[kind].insert_one({"_id": record["id"], **record})
            return True
        except DuplicateKeyError:
            return False
    return bool(sql("INSERT OR IGNORE INTO records VALUES (?,?,?) RETURNING id",
                    (kind, record["id"], json.dumps(record))))


def records(kind, key=None):
    if mongo is not None:
        query = {} if key is None else {"_id": key}
        return list(mongo[kind].find(query, {"_id": 0}).sort("created", 1))
    query = "SELECT body FROM records WHERE kind=?"
    rows = sql(query + " ORDER BY rowid", (kind,)) if key is None else sql(query + " AND id=?", (kind, key))
    return [json.loads(body) for body, in rows]


def cached(key, compute):
    if cache is not None:
        try:
            value = cache.get(key)
            if value:
                return json.loads(value)
        except RedisError:
            pass
    result = compute()
    if cache is not None:
        try:
            cache.setex(key, 3600, json.dumps(result))
        except RedisError:
            pass
    return result
