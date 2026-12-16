"""Reviewed line groups for local service playbooks. No action or permission is granted."""

import hashlib
import json
import re
import subprocess
import time
from pathlib import Path

import engine as e
import httpx

VERSION = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
HOLD = "HOLD | Review required. No quote, production or delivery authorized."
GATE = "Review only | Verify permission before production. Human approval and manual delivery required."


def matches(q, phrases):
    if (
        not isinstance(phrases, list)
        or not phrases
        or len(phrases) > 100
        or any(not isinstance(s, str) or not s.strip() or len(s) > 100 for s in phrases)
    ):
        raise ValueError("Invalid terms")
    return any(
        re.search(r"(?<!\w)" + re.escape(s.casefold()) + r"(?!\w)", q.casefold()) for s in phrases
    )


def validate(spec, source, lines):
    if spec["sha256"] != hashlib.sha256(source.encode()).hexdigest():
        raise ValueError("Source changed")
    topics = spec["topics"]
    if not isinstance(topics, list) or not 1 <= len(topics) <= 32:
        raise ValueError("Invalid topics")
    for topic in topics:
        name = topic["name"]
        if (
            not isinstance(name, str)
            or not re.fullmatch(r"[\w -]{1,60}", name)
            or e.scrub(name) != name
        ):
            raise ValueError("Invalid name")
        matches("", topic["terms"])
        if "hints" in topic:
            matches("", topic["hints"])
    for group in [spec["policy"], *(t["lines"] for t in topics)]:
        if (
            not isinstance(group, list)
            or not group
            or len(group) > 100
            or any(
                type(i) is not int
                or not 1 <= i <= len(lines)
                or not lines[i - 1].strip()
                or "[REDACTED]" in lines[i - 1]
                for i in group
            )
        ):
            raise ValueError("Incomplete or masked evidence")
    matches("", spec["restrictions"])
    matches("", spec["approval"])


def route(spec, q, mode):
    if matches(q, spec["restrictions"]) or re.search(
        r"\b(?:ai|artificial intelligence)(?: tools?| use| generation)? (?:is |are )?(?:not (?:allowed|permitted|acceptable)|prohibited|forbidden|banned)\b",
        q,
        re.I,
    ):
        return "restricted", []
    if matches(q, spec["approval"]):
        return "approval", []
    topics = spec["topics"]
    found = [i for i, t in enumerate(topics) if matches(q, t["terms"])]
    if found:
        return ("rules" if len(found) == 1 else "mixed"), found
    if mode != "search" and e.config()[0] != "lite":
        try:
            ids = e.rank(q, {i + 1: t["name"] for i, t in enumerate(topics)}, classify=True)
            if len(ids) == 1:
                topic = topics[ids[0] - 1]
                if not matches(q, topic.get("hints", topic["name"].split())):
                    return "unknown", []
                # Reject position-biased classifications. Disagreement always stays on hold.
                if len(topics) > 1:
                    reverse = {i + 1: t["name"] for i, t in enumerate(reversed(topics))}
                    check = e.rank(q, reverse, classify=True)
                    if check != [len(topics) + 1 - ids[0]]:
                        return "unknown", []
                return "suggestion", [ids[0] - 1]
        except (
            httpx.HTTPError,
            OSError,
            subprocess.SubprocessError,
            ValueError,
            TypeError,
            KeyError,
            IndexError,
        ):
            pass
    return "unknown", []


def answer(source, raw, query, mode, budget):
    start = time.perf_counter()
    if not 400 <= budget <= 12000 or mode not in {"auto", "semantic", "search"}:
        raise ValueError("Invalid mode or budget")
    q = query.strip()
    if not 1 <= len(q) <= 300 or e.scrub(q) != q or len(q.splitlines()) != 1:
        return HOLD
    try:
        if len(raw) > 64000 or len(source) > 1_000_000:
            return HOLD
        spec = json.loads(raw)
        lines = e.scrub(source).splitlines()
        validate(spec, source, lines)
    except (ValueError, KeyError, TypeError, RecursionError):
        return HOLD + " Check playbook hash, line numbers and redactions."
    # Only classifications are cached. Every request revalidates the current source.
    key = hashlib.sha256(
        json.dumps([e.VERSION, VERSION, q, mode, e.config(), raw]).encode()
    ).hexdigest()
    db = e.db_open()
    try:
        hit = db.execute(
            "SELECT selection,ms FROM cache WHERE id=? AND stamp>?", (key, time.time() - 604800)
        ).fetchone()
        kind, ids = json.loads(hit[0]) if hit else route(spec, q, mode)
        prefix = ("cache | " if hit else "") + kind + " | "
        if kind == "rules":
            numbers = spec["topics"][ids[0]]["lines"]
            note = GATE
        else:
            numbers = spec["policy"]
            note = HOLD
            if kind == "suggestion":
                note += " Possible topic: " + spec["topics"][ids[0]]["name"]
        body = "\n".join(f"{n}: {lines[n - 1]}" for n in numbers)
        result = prefix + note + "\n" + body
        if len(result) > budget:
            result = (
                HOLD
                + f" Full evidence needs {len(result)} characters. Increase budget or inspect source."
            )
        ms = (time.perf_counter() - start) * 1000
        with db:
            if not hit and kind == "suggestion":
                db.execute(
                    "INSERT OR REPLACE INTO cache VALUES(?,?,?,?)",
                    (key, json.dumps([kind, ids]), time.time(), ms),
                )
                db.execute(
                    "DELETE FROM cache WHERE id IN (SELECT id FROM cache ORDER BY stamp DESC LIMIT -1 OFFSET 500)"
                )
            db.execute(
                "INSERT INTO calls VALUES(?,?,?,?,?,?)",
                (kind, int(bool(hit)), len(source), len(result), ms, hit[1] - ms if hit else None),
            )
            db.execute("DELETE FROM calls WHERE rowid<=(SELECT max(rowid)-10000 FROM calls)")
        return result
    finally:
        db.close()
