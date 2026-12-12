#!/usr/bin/env python3
"""DDLGate: static lock-risk linter for Laravel migrations on PostgreSQL.

Standard library only. It reads PHP migration files as text (it never runs PHP,
never connects to a database and never uses the network) and reports operations
that block writes, rewrite a table or hold a long ACCESS EXCLUSIVE lock, each
with a safer alternative.

Usage:
  python3 -I ddlgate.py check [PATH ...] [--pg-version 15] [--laravel-version 12.23]
                                  [--config ddlgate.json] [--format text|json]
                                  [--fail-on error|warn|never]
  python3 -I ddlgate.py rules
  python3 -I ddlgate.py explain LS-01

PATH is a migration file or a directory (default: database/migrations).
Exit codes: 0 no finding at or above --fail-on, 1 findings, 2 usage or input error.

It is a heuristic reader, not a PHP parser. See references/limits.md.
"""
import argparse
import json
import os
import re
import stat
import sys

MAX_MIGRATION_BYTES = 4 * 1024 * 1024
MAX_METADATA_BYTES = 4 * 1024 * 1024


class InputError(ValueError):
    pass


def contained_path(path, directory):
    resolved = os.path.realpath(path)
    target = os.path.normcase(resolved)
    root = os.path.normcase(directory)
    if not target.startswith(os.path.join(root, "")) and target != root:
        raise InputError("path resolves outside input directory %s: %s" % (directory, path))
    return resolved


def scan_directory(path):
    absolute = os.path.abspath(path)
    return contained_path(absolute, os.path.realpath(os.path.dirname(absolute)))


def read_input(path, limit, errors="strict", directory=None):
    target = contained_path(path, directory) if directory is not None else path
    expected = os.stat(target)
    if not stat.S_ISREG(expected.st_mode):
        raise InputError("not a regular file: %s" % path)
    with open(target, "rb") as fh:
        before = os.fstat(fh.fileno())
        if not os.path.samestat(expected, before):
            raise InputError("file changed before reading: %s" % path)
        if before.st_size > limit:
            raise InputError("file exceeds %d byte limit: %s" % (limit, path))
        data = fh.read(limit + 1)
        after = os.fstat(fh.fileno())
    if len(data) > limit:
        raise InputError("file exceeds %d byte limit: %s" % (limit, path))
    before_stamp = (before.st_size, before.st_mtime_ns, before.st_ctime_ns)
    after_stamp = (after.st_size, after.st_mtime_ns, after.st_ctime_ns)
    if before_stamp != after_stamp or len(data) != after.st_size:
        raise InputError("file changed while reading: %s" % path)
    return data.decode("utf-8", errors).replace("\r\n", "\n").replace("\r", "\n")

VERSION = "0.1.0"

# id -> (severity, short title)
RULES = {
    "LS-00": ("error", "A waiver comment must give a reason"),
    "LS-01": ("error", "Index or unique constraint built on an existing table without CONCURRENTLY"),
    "LS-02": ("error", "CREATE INDEX CONCURRENTLY inside a migration transaction"),
    "LS-03": ("error", "Raw CREATE INDEX without CONCURRENTLY on an existing table"),
    "LS-04": ("error", "NOT NULL column added without a default"),
    "LS-05": ("error", "Column added with a default or kind that rewrites the table"),
    "LS-06": ("warn", "Column type change can rewrite the table"),
    "LS-07": ("error", "SET NOT NULL scans the table under an exclusive lock"),
    "LS-08": ("error", "Foreign key or CHECK constraint added without NOT VALID"),
    "LS-09": ("warn", "Rename breaks code that is still running"),
    "LS-10": ("warn", "Drop removes something running code may still use"),
    "LS-11": ("warn", "DROP INDEX without CONCURRENTLY or DROP CONSTRAINT"),
    "LS-12": ("warn", "Data backfill in the same migration as a schema change"),
    "LS-13": ("warn", "No lock_timeout set before a lock-heavy change"),
    "LS-14": ("warn", "VALIDATE CONSTRAINT runs inside the transaction that added it"),
}

# Rules that only matter for tables that are big or busy. A table listed under
# "small_tables" in the config skips these. Correctness rules always apply.
SIZE_RULES = {"LS-01", "LS-03", "LS-05", "LS-06", "LS-07", "LS-08", "LS-09", "LS-10", "LS-11", "LS-12", "LS-13", "LS-14"}

COLUMN_METHODS = {
    "bigIncrements", "bigInteger", "binary", "boolean", "char", "dateTime", "dateTimeTz", "date", "decimal",
    "double", "enum", "float", "foreignId", "foreignIdFor", "foreignUlid", "foreignUuid", "geography", "geometry",
    "id", "increments", "integer", "integerIncrements", "ipAddress", "json", "jsonb", "longText", "macAddress",
    "mediumIncrements", "mediumInteger", "mediumText", "morphs", "nullableMorphs", "nullableUlidMorphs",
    "nullableUuidMorphs", "rememberToken", "set", "smallIncrements", "smallInteger", "softDeletes",
    "softDeletesTz", "string", "text", "time", "timeTz", "timestamp", "timestampTz", "timestamps",
    "timestampsTz", "tinyIncrements", "tinyInteger", "tinyText", "ulid", "ulidMorphs", "unsignedBigInteger",
    "unsignedInteger", "unsignedMediumInteger", "unsignedSmallInteger", "unsignedTinyInteger", "uuid",
    "uuidMorphs", "vector", "year", "unsignedDecimal", "rawColumn", "bigserial", "addColumn",
}
ALWAYS_NULLABLE = {"timestamps", "timestampsTz", "softDeletes", "softDeletesTz", "rememberToken",
                   "nullableMorphs", "nullableUlidMorphs", "nullableUuidMorphs"}
IDENTITY_METHODS = {"id", "increments", "bigIncrements", "integerIncrements", "mediumIncrements",
                    "smallIncrements", "tinyIncrements", "bigserial"}
INDEX_METHODS = {"index", "unique", "primary", "fullText", "spatialIndex", "rawIndex"}
DROP_COLUMN = {"dropColumn", "dropColumns", "dropSoftDeletes", "dropSoftDeletesTz", "dropTimestamps",
               "dropTimestampsTz", "dropRememberToken", "dropMorphs", "dropConstrainedForeignId"}
DROP_INDEX = {"dropIndex", "dropUnique", "dropPrimary", "dropFullText", "dropSpatialIndex"}
VOLATILE = re.compile(r"\b(random|gen_random_uuid|uuidv[47]|uuid_generate_v\d\w*|clock_timestamp|timeofday|nextval|"
                      r"setseed|txid_current|pg_current_\w+|gen_random_bytes)\s*\(", re.I)

DOCS = {
    "LS-00": "A ddlgate-ignore comment without a reason hides a risk without explaining it. Write: // ddlgate-ignore LS-01: table has 2,000 rows",
    "LS-01": "A plain CREATE INDEX takes a lock that blocks inserts, updates and deletes until the build finishes. Build it with CONCURRENTLY. In Laravel 12.23 and later use ->online() on the index; on older versions use DB::statement('CREATE INDEX CONCURRENTLY ...'). Both need public $withinTransaction = false; on the migration class.",
    "LS-02": "CREATE INDEX CONCURRENTLY cannot run inside a transaction block. Laravel wraps migrations in a transaction on PostgreSQL unless the class sets public $withinTransaction = false;",
    "LS-03": "Same risk as LS-01, written as raw SQL. Add CONCURRENTLY and set $withinTransaction = false. A failed concurrent build leaves an invalid index that must be dropped before retrying.",
    "LS-04": "Laravel columns are NOT NULL unless you say ->nullable(). Adding one without a default fails as soon as the table has rows. Add it nullable (or with a constant default), backfill in batches, then tighten with the NOT VALID check pattern in LS-07.",
    "LS-05": "Since PostgreSQL 11 a constant default is stored in the catalog and the add is fast. A volatile default (random(), gen_random_uuid(), clock_timestamp(), nextval), a stored generated column or an identity/serial column forces a rewrite of every row under an exclusive lock. Add the column without a default, backfill in batches, then set the default for new rows. Before PostgreSQL 11 every default rewrites the table.",
    "LS-06": "ALTER COLUMN ... TYPE can rewrite the whole table under ACCESS EXCLUSIVE. Some changes are metadata-only (for example widening a varchar limit), which is why this is a warning. Verify on a copy. Safer route: add a new column, backfill in batches, switch the code, drop the old column.",
    "LS-07": "SET NOT NULL scans the whole table while holding ACCESS EXCLUSIVE. Instead: ADD CONSTRAINT ... CHECK (col IS NOT NULL) NOT VALID; VALIDATE CONSTRAINT (reads and writes continue); SET NOT NULL (PostgreSQL 12+ skips the scan because the valid check proves it); then drop the check. PostgreSQL 18 can add NOT NULL ... NOT VALID directly.",
    "LS-08": "Adding a foreign key or CHECK constraint normally validates every row while holding a strong lock. Add it NOT VALID (fast, enforces new writes), then run VALIDATE CONSTRAINT separately, which allows concurrent reads and writes.",
    "LS-09": "Renaming a column or table breaks any application instance that still uses the old name during the deploy. Add the new name, copy data, move the code, then drop the old one (expand and contract).",
    "LS-10": "Dropping a column or table breaks running code that still reads it, and cannot be undone by a rollback of the code. Ship the code that stops using it first, then drop in a later release.",
    "LS-11": "DROP INDEX takes ACCESS EXCLUSIVE on the table. DROP INDEX CONCURRENTLY does not block queries, but also cannot run inside a transaction block, and it cannot drop an index that backs a constraint (unique or primary key): dropping those takes ACCESS EXCLUSIVE briefly, so set lock_timeout.",
    "LS-12": "Locks taken by a schema change are held until the migration's transaction ends. A backfill in the same migration extends that lock for as long as the update runs. Backfill in a separate migration or job, in batches.",
    "LS-13": "A DDL statement that waits for a lock blocks every query queued behind it. SET lock_timeout makes the migration fail fast instead of freezing the table. Inside the migration transaction use SET LOCAL lock_timeout = '5s'.",
    "LS-14": "A lock is held until the transaction ends. If NOT VALID and VALIDATE CONSTRAINT run in the same transaction, the validation scan runs while the strong lock from ADD CONSTRAINT is still held. Put VALIDATE CONSTRAINT in its own migration, or set $withinTransaction = false.",
}

FIXES = {
    "LS-00": "Add a reason: // ddlgate-ignore LS-01: table has 2,000 rows",
    "LS-01": "Build it CONCURRENTLY (see the version note) and set public $withinTransaction = false;",
    "LS-02": "Set public $withinTransaction = false; on the migration class.",
    "LS-03": "Use CREATE INDEX CONCURRENTLY and run it outside a transaction block.",
    "LS-04": "Add the column ->nullable() (or with a constant default), backfill in batches, then enforce NOT NULL via a validated CHECK.",
    "LS-05": "Add the column without a default, backfill in batches, then set the default for new rows.",
    "LS-06": "Verify on a copy; if it rewrites, add a new column, backfill, switch code, drop the old one.",
    "LS-07": "ADD CONSTRAINT ... CHECK (col IS NOT NULL) NOT VALID; VALIDATE CONSTRAINT; then SET NOT NULL.",
    "LS-08": "Add it NOT VALID, then run VALIDATE CONSTRAINT in a separate migration.",
    "LS-09": "Expand and contract: add the new name, copy data, move the code, drop the old name later.",
    "LS-10": "Ship the code that stops using it first, then drop it in a later release.",
    "LS-11": "Use DROP INDEX CONCURRENTLY outside a transaction block.",
    "LS-12": "Move the backfill to its own migration or a queued job, in batches.",
    "LS-13": "Run SET LOCAL lock_timeout = '5s' first so the migration fails fast instead of queueing.",
    "LS-14": "Put VALIDATE CONSTRAINT in its own migration.",
}


class Finding(object):
    def __init__(self, rule, file, line, table, message, fix=""):
        self.rule, self.file, self.line, self.table, self.message, self.fix = rule, file, line, table, message, fix

    @property
    def severity(self):
        return RULES[self.rule][0]

    def as_dict(self):
        return {"rule": self.rule, "severity": self.severity, "file": self.file, "line": self.line,
                "table": self.table, "message": self.message, "fix": self.fix}


# ------------------------------------------------------------------ PHP text helpers

def strip_comments(src):
    """Blank out PHP comments (keeping offsets and newlines) and collect waiver comments."""
    out, waivers, i, n = [], [], 0, len(src)
    while i < n:
        c = src[i]
        if c in "'\"":
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == "\\" else 1
            out.append(src[i:j + 1])
            i = j + 1
        elif src.startswith("<<<", i):
            m = re.match(r"<<<[ \t]*(['\"]?)(\w+)\1[ \t]*\r?\n", src[i:])
            if m:
                end = re.compile(r"^[ \t]*%s\b" % re.escape(m.group(2)), re.M).search(src, i + m.end())
                j = end.end() if end else n
                out.append(src[i:j])
                i = j
            else:
                out.append(c)
                i += 1
        elif src.startswith("/*", i) or src.startswith("//", i) or c == "#":
            if c == "#" and src.startswith("#[", i):  # PHP attribute, not a comment
                out.append(c)
                i += 1
                continue
            if src.startswith("/*", i):
                j = src.find("*/", i + 2)
                j = n if j < 0 else j + 2
            else:
                j = src.find("\n", i)
                j = n if j < 0 else j
            text = src[i:j]
            line = src.count("\n", 0, i) + 1
            for m in re.finditer(r"ddlgate-ignore(-file)?\s+(LS-\d\d)(?:\s*[:\-]\s*(\S.*?))?\s*(?:\*/)?\s*$", text, re.M):
                waivers.append({"rule": m.group(2), "file_wide": bool(m.group(1)), "reason": (m.group(3) or "").strip(" */"),
                                "line": line + text.count("\n", 0, m.start())})
            out.append(re.sub(r"[^\n]", " ", text))
            i = j
        else:
            out.append(c)
            i += 1
    return "".join(out), waivers


def match_bracket(s, start, open_c, close_c):
    """Index of the bracket that closes the one at `start` (strings are skipped), or -1."""
    depth, i, n = 0, start, len(s)
    while i < n:
        c = s[i]
        if c in "'\"":
            i += 1
            while i < n and s[i] != c:
                i += 2 if s[i] == "\\" else 1
        elif c == open_c:
            depth += 1
        elif c == close_c:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def flatten_control(body):
    """Turn if/foreach/while/for headers, else and braces into `;` so guarded statements are still seen (same length)."""
    out, i, n = list(body), 0, len(body)
    hdr = re.compile(r"\b(?:elseif|if|foreach|while|for)\s*\(")
    while True:
        m = hdr.search(body, i)
        if not m:
            break
        op = m.end() - 1
        cl = match_bracket(body, op, "(", ")")
        if cl < 0:
            break
        for k in range(m.start(), cl + 1):
            out[k] = ";" if k == m.start() else " "
        i = cl + 1
    flat = "".join(out)
    return re.sub(r"""('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")|\belse\b|[{}]""",
                  lambda m: m.group(1) or ";" + " " * (len(m.group(0)) - 1), flat)


def split_statements(body, sql=False):
    """Split on top-level semicolons. Returns [(offset, text)]. With sql=True, dollar-quoted bodies stay whole."""
    out, depth, i, last, n = [], 0, 0, 0, len(body)
    while i < n:
        c = body[i]
        if sql and c == "$":
            dm = re.match(r"\$(\w*)\$", body[i:])
            if dm and (i == 0 or not (body[i - 1].isalnum() or body[i - 1] == "_")):
                end = body.find(dm.group(0), i + len(dm.group(0)))
                if end >= 0:
                    i = end + len(dm.group(0))
                    continue
        if c in "'\"":
            i += 1
            while i < n and body[i] != c:
                i += 2 if body[i] == "\\" else 1
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == ";" and depth == 0:
            out.append((last, body[last:i]))
            last = i + 1
        i += 1
    if body[last:].strip():
        out.append((last, body[last:]))
    return out


def parse_chain(stmt):
    """`$table->string('x', 50)->nullable()` -> ('table', [('string', "'x', 50"), ('nullable', '')])."""
    m = re.match(r"\s*(?:\$\w+\s*=\s*)?\$(\w+)\s*", stmt)
    if not m:
        return None, []
    var = m.group(1)
    pos, chain = m.end(), []
    while True:
        m = re.compile(r"\s*->\s*(\w+)\s*\(").match(stmt, pos)
        if not m:
            break
        op = m.end() - 1
        cl = match_bracket(stmt, op, "(", ")")
        if cl < 0:
            break
        chain.append((m.group(1), stmt[op + 1:cl]))
        pos = cl + 1
    return var, chain


def first_string(args):
    m = re.match(r"\s*(['\"])(.*?)\1", args, re.S)
    return m.group(2) if m else None


def find_method_body(src, name):
    m = re.search(r"function\s+%s\s*\([^)]*\)\s*(?::\s*\w+\s*)?\{" % name, src)
    if not m:
        return None
    op = m.end() - 1
    cl = match_bracket(src, op, "{", "}")
    return (op + 1, cl) if cl > 0 else None


def line_of(src, offset):
    return src.count("\n", 0, offset) + 1


# ------------------------------------------------------------------ analysis

class Context(object):
    def __init__(self, pg, laravel, small, ignore):
        self.pg, self.laravel, self.small, self.ignore = pg, laravel, set(small), set(ignore)
        self.checks = {}  # table -> constraint name -> (column, validated)


_IDENT = r'(?:"[^"]+"|\w+)'
_QNAME = r"(%s(?:\.%s)?)" % (_IDENT, _IDENT)


def bare(name):
    """`"public"."orders"` -> `orders`"""
    return name.split(".")[-1].strip('"')


_TIMEOUT_RE = re.compile(r"SET\s+(?:LOCAL\s+|SESSION\s+)?lock_timeout\s*(?:=|TO)\s*['\"]?([\w.]+)['\"]?", re.I)


def timeout_offset(text):
    """Offset of the first lock_timeout setting that actually limits waiting, else None."""
    for m in _TIMEOUT_RE.finditer(text):
        v = m.group(1).lower()
        if v in ("default",) or re.fullmatch(r"(?:0+(?:\.0+)?|\.0+)(?:ms|s|min|h|d)?", v):
            continue
        return m.start()
    return None


def sql_name(name):
    return tuple(part[1:-1] if part.startswith('"') else part.lower()
                 for part in re.findall(_IDENT, name))


_ADD_CHECK = re.compile(r"ADD\s+CONSTRAINT\s+(%s)\s+CHECK\s*\(\s*(%s)\s+IS\s+NOT\s+NULL\s*\)(\s+NOT\s+VALID)?" % (_IDENT, _IDENT), re.I)
_DROP_CHECK = re.compile(r"DROP\s+CONSTRAINT\s+(?:IF\s+EXISTS\s+)?(%s)" % _IDENT, re.I)
_VALIDATE_CHECK = re.compile(r"VALIDATE\s+CONSTRAINT\s+(%s)" % _IDENT, re.I)


def online_hint(ctx):
    if ctx.laravel is None:
        return "On Laravel 12.23+ use ->online() on the index; on older versions use DB::statement('CREATE INDEX CONCURRENTLY ...'). Either way set public $withinTransaction = false;"
    if ctx.laravel >= (12, 23):
        return "Add ->online() to the index and set public $withinTransaction = false; on the migration class."
    return ("Laravel %d.%d has no ->online() (added in 12.23). Use DB::statement('CREATE INDEX CONCURRENTLY ...') "
            "and set public $withinTransaction = false; on the migration class." % ctx.laravel)


def analyze_source(path, text, ctx):
    src, waivers = strip_comments(text)
    findings = []

    def add(rule, offset, table, message, fix=""):
        findings.append(Finding(rule, path, line_of(src, offset), table, message, fix or FIXES[rule]))

    body_span = find_method_body(src, "up")
    if not body_span:
        return findings, waivers
    b0, b1 = body_span
    up = src[b0:b1]
    in_tx = not re.search(r"\bwithinTransaction\s*=\s*false\b", src)
    created = {first_string(m.group(1)) for m in re.finditer(r"Schema::(?:connection\([^)]*\)->)?create\s*\(([^,]+),", up)}
    created.discard(None)
    created = {bare(c) for c in created}
    # A create guarded by hasTable means the table may already exist in production.
    created -= {bare(first_string(m.group(1)) or "") for m in re.finditer(r"Schema::(?:connection\([^)]*\)->)?hasTable\s*\(([^)]*)\)", up)}
    state = {"lock_heavy": False, "backfill": False, "alter": False, "ntvalid": False, "validate": False,
             "timeout_at": timeout_offset(up), "first_heavy": None, "base": b0}

    def heavy(offset):
        state["lock_heavy"] = True
        if state["first_heavy"] is None or offset < state["first_heavy"]:
            state["first_heavy"] = offset

    # ---- Schema::table closures
    head = r"Schema::(?:connection\([^)]*\)->)?table\s*\(\s*(['\"])([\w.\"]+)\1\s*,\s*(?:static\s+)?"
    rtype = r"(?::\s*\??[\w\\]+\s*)?"
    closure_re = re.compile(head + r"function\s*\(([^)]*)\)\s*(?:use\s*\([^)]*\)\s*)?" + rtype + r"\{")
    arrow_re = re.compile(head + r"fn\s*\(([^)]*)\)\s*" + rtype + r"=>")
    for m in arrow_re.finditer(up):
        table = bare(m.group(2))
        if table in created:
            continue
        open_paren = up.find("(", m.start())
        end = match_bracket(up, open_paren, "(", ")")
        stmt_end = end if end > 0 else len(up)
        avar = re.search(r"\$(\w+)", m.group(3))
        _table_statement(up[m.end():stmt_end], b0 + m.end() + (len(up[m.end():stmt_end]) - len(up[m.end():stmt_end].lstrip())),
                         table, ctx, add, in_tx, state, avar.group(1) if avar else None)
    for m in closure_re.finditer(up):
        table = bare(m.group(2))
        if table in created:
            continue
        op = m.end() - 1
        cl = match_bracket(up, op, "{", "}")
        if cl < 0:
            continue
        base = b0 + op + 1
        var = re.search(r"\$(\w+)", m.group(3))
        for off, stmt in split_statements(flatten_control(up[op + 1:cl])):
            at = base + off + (len(stmt) - len(stmt.lstrip()))
            _table_statement(stmt, at, table, ctx, add, in_tx, state, var.group(1) if var else None)

    # ---- top-level Schema calls
    for m in re.finditer(r"Schema::(?:connection\([^)]*\)->)?(rename|drop|dropIfExists)\s*\(([^;]*)\)\s*;", up):
        kind = m.group(1)
        at = b0 + m.start()
        tname = first_string(m.group(2))
        if kind == "rename":
            _emit(ctx, add, "LS-09", at, tname, "Schema::rename changes a table name that running code may still use.")
            heavy(at)
        else:
            _emit(ctx, add, "LS-10", at, tname, "Schema::%s removes a table that running code may still use." % kind)

    # ---- raw SQL
    for m in re.finditer(r"(?:DB::|->)(?:statement|unprepared)\s*\(\s*(?:(['\"])(.*?)(?<!\\)\1|<<<[ \t]*(['\"]?)(\w+)\3[ \t]*\r?\n(.*?)\r?\n[ \t]*\4)", up, re.S):
        sql = m.group(2) if m.group(2) is not None else m.group(5)
        sql_start = m.start(2) if m.group(2) is not None else m.start(5)
        for off, piece in split_statements(sql, sql=True):
            if piece.strip():
                _raw_sql(piece, b0 + sql_start + off + (len(piece) - len(piece.lstrip())), ctx, add, in_tx, state, created)

    # ---- backfill
    backfill_src = re.sub(r"DB::table\(\s*(['\"])([\w.\"]+)\1\s*\)[^;]*;", lambda m: "" if bare(m.group(2)) in created else m.group(0), up)
    if re.search(r"DB::table\([^)]*\)[^;]*->(update|delete|insert)\b|->each\s*\(|::query\(\)->update|\bUPDATE\s+\"?\w+\"?\s+SET\b|::where\([^;]*->update\(", backfill_src, re.I | re.S):
        if state["alter"] and in_tx:
            m = re.search(r"DB::table|->each\s*\(|\bUPDATE\b|->update\(", up, re.I)
            _emit(ctx, add, "LS-12", b0 + (m.start() if m else 0), None,
                  "This migration changes the schema and also rewrites data. Locks from the schema change stay held while the data update runs.")
    # ---- VALIDATE inside the transaction that added NOT VALID
    if in_tx and state["ntvalid"] and state["validate"]:
        _emit(ctx, add, "LS-14", b0, None, "VALIDATE CONSTRAINT runs in the same transaction as ADD CONSTRAINT ... NOT VALID.")
    # ---- lock_timeout
    _lock_timeout_check(ctx, add, state, b0)
    return findings, waivers


def _lock_timeout_check(ctx, add, state, base):
    fh, ta = state["first_heavy"], state["timeout_at"]
    if not state["lock_heavy"]:
        return
    if ta is None:
        _emit(ctx, add, "LS-13", fh if fh is not None else base, None, "This migration takes a strong lock but never sets lock_timeout.")
    elif fh is not None and fh < ta + state["base"]:
        _emit(ctx, add, "LS-13", fh, None, "lock_timeout is set after the first lock-heavy statement, so it does not protect it.")


def analyze_sql_file(path, text, ctx):
    """Plain .sql migrations (any framework on PostgreSQL). Autocommit unless BEGIN is present."""
    waivers = []
    for m in re.finditer(r"--\s*ddlgate-ignore(-file)?\s+(LS-\d\d)(?:\s*[:\-]\s*(\S.*?))?\s*$", text, re.M):
        waivers.append({"rule": m.group(2), "file_wide": bool(m.group(1)), "reason": (m.group(3) or "").strip(),
                        "line": text.count("\n", 0, m.start()) + 1})
    findings = []
    stripped = re.sub(r"--[^\n]*", lambda m: " " * len(m.group(0)), text)
    in_tx = bool(re.search(r"^\s*BEGIN\b|^\s*START\s+TRANSACTION\b", stripped, re.I | re.M))
    state = {"lock_heavy": False, "backfill": False, "alter": False, "ntvalid": False, "validate": False,
             "timeout_at": timeout_offset(stripped), "first_heavy": None, "base": 0}
    created = set(bare(m.group(1)) for m in re.finditer(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?" + _QNAME, stripped, re.I))

    def add(rule, offset, table, message, fix=""):
        findings.append(Finding(rule, path, line_of(text, offset), table, message, fix or FIXES[rule]))

    for off, stmt in split_statements(stripped, sql=True):
        if stmt.strip():
            _raw_sql(stmt, off + (len(stmt) - len(stmt.lstrip())), ctx, add, in_tx, state, created)
    if in_tx and state["ntvalid"] and state["validate"]:
        _emit(ctx, add, "LS-14", 0, None, "VALIDATE CONSTRAINT runs in the same transaction as ADD CONSTRAINT ... NOT VALID.")
    _lock_timeout_check(ctx, add, state, 0)
    return findings, waivers


def _emit(ctx, add, rule, offset, table, message, fix=""):
    if rule in ctx.ignore:
        return
    if rule in SIZE_RULES and table and table in ctx.small:
        return
    add(rule, offset, table, message, fix)


MORPHS = {"morphs", "nullableMorphs", "uuidMorphs", "nullableUuidMorphs", "ulidMorphs", "nullableUlidMorphs"}


def _truthy_online(chain_args):
    for key in ("online", "concurrently"):  # concurrently() comes from tpetry/laravel-postgresql-enhanced
        if key in chain_args and chain_args[key].strip().lower() not in ("false", "0"):
            return True
    return False


def _table_statement(stmt, at, table, ctx, add, in_tx, state, expect_var=None):
    var, chain = parse_chain(stmt)
    if not chain or (expect_var and var != expect_var):
        return
    names = [c[0] for c in chain]
    first, first_args = chain[0]
    mods = set(names[1:])
    chain_args = dict(chain[1:])

    def heavy():
        state["lock_heavy"] = True
        if state["first_heavy"] is None or at < state["first_heavy"]:
            state["first_heavy"] = at

    is_primary = first == "primary" or "primary" in mods
    is_index = (first in INDEX_METHODS or first in MORPHS
                or (first in COLUMN_METHODS and mods & {"index", "unique", "primary", "fullText", "spatialIndex"}))
    if is_index:
        state["alter"] = True
        concurrent = _truthy_online(chain_args) and not is_primary
        if concurrent:
            if in_tx:
                _emit(ctx, add, "LS-02", at, table, "->online() builds the index CONCURRENTLY, which fails inside the migration transaction.",
                      "Set public $withinTransaction = false; on the migration class.")
        elif is_primary:
            _emit(ctx, add, "LS-01", at, table, "Adding a primary key to existing table '%s' builds an index under a write-blocking lock; ->online() does not apply to primary keys." % table,
                  "Build a UNIQUE index CONCURRENTLY first, then ALTER TABLE ... ADD PRIMARY KEY USING INDEX.")
            heavy()
        else:
            why = "Index on existing table '%s' blocks writes while it builds." % table
            if first in MORPHS:
                why = "%s() creates an index on existing table '%s' that blocks writes while it builds." % (first, table)
            _emit(ctx, add, "LS-01", at, table, why, online_hint(ctx))
            heavy()
    if first in COLUMN_METHODS and first not in INDEX_METHODS:
        _column(first, first_args, mods, chain, at, table, ctx, add, state, heavy)
    if first == "foreign" or "constrained" in mods or (first in COLUMN_METHODS and "references" in mods):
        state["alter"] = True
        _emit(ctx, add, "LS-08", at, table, "Foreign key on existing table '%s' validates every row under a strong lock." % table,
              "Use DB::statement('ALTER TABLE ... ADD CONSTRAINT ... FOREIGN KEY ... NOT VALID'), then VALIDATE CONSTRAINT in a separate migration.")
        heavy()
    if first == "renameColumn":
        state["alter"] = True
        _emit(ctx, add, "LS-09", at, table, "renameColumn on '%s' breaks code that still uses the old name." % table)
        heavy()
    if first in DROP_COLUMN:
        state["alter"] = True
        _emit(ctx, add, "LS-10", at, table, "%s on '%s' removes columns that running code may still read." % (first, table))
        heavy()
    if first == "dropForeign":
        state["alter"] = True
        heavy()
    if first in DROP_INDEX:
        state["alter"] = True
        if first in ("dropUnique", "dropPrimary"):
            _emit(ctx, add, "LS-11", at, table, "%s on '%s' drops a constraint, which takes ACCESS EXCLUSIVE; PostgreSQL has no concurrent form for constraint-backed indexes." % (first, table),
                  "Set lock_timeout and keep the lock short; create any replacement index CONCURRENTLY first.")
        else:
            _emit(ctx, add, "LS-11", at, table, "%s on '%s' takes ACCESS EXCLUSIVE." % (first, table),
                  "Use DB::statement('DROP INDEX CONCURRENTLY ...') with public $withinTransaction = false;")
        heavy()


def _is_raw_expr(args):
    return bool(re.search(r"\braw\s*\(|\bExpression\b|\bDB::", args))


def _column(first, args, mods, chain, at, table, ctx, add, state, heavy):
    state["alter"] = True
    heavy()
    chain_args = dict(chain[1:])
    if "change" in mods:
        if "nullable" in mods and chain_args.get("nullable", "x").strip() in ("false", "False"):
            _emit(ctx, add, "LS-07", at, table, "->nullable(false)->change() on '%s' becomes SET NOT NULL and scans the table." % table)
        else:
            _emit(ctx, add, "LS-06", at, table, "->change() on '%s' restates the column type and may rewrite the table." % table)
        return
    nullable = first in ALWAYS_NULLABLE or ("nullable" in mods and chain_args.get("nullable", "").strip() not in ("false", "False"))
    default_args = chain_args.get("default")
    null_default = default_args is not None and default_args.strip().lower() == "null"
    has_default = (default_args is not None and not null_default) or "useCurrent" in mods
    if first in IDENTITY_METHODS or "autoIncrement" in mods or "storedAs" in mods or "generatedAs" in mods:
        _emit(ctx, add, "LS-05", at, table, "Adding an identity, serial or stored generated column to '%s' rewrites every row." % table)
        return
    if default_args is not None and _is_raw_expr(default_args) and VOLATILE.search(default_args):
        _emit(ctx, add, "LS-05", at, table, "Volatile default on new column of '%s' rewrites every row." % table)
        return
    if ctx.pg is not None and ctx.pg < 11 and has_default:
        _emit(ctx, add, "LS-05", at, table, "On PostgreSQL %d a default on ADD COLUMN rewrites the table (fast defaults arrived in 11)." % ctx.pg)
        return
    if not nullable and not has_default:
        _emit(ctx, add, "LS-04", at, table, "Column added to existing table '%s' is NOT NULL with no default; it fails once the table has rows." % table)


def _split_top(text, sep):
    parts, depth, i, last, n = [], 0, 0, 0, len(text)
    while i < n:
        c = text[i]
        if c in "'\"":
            j = i + 1
            while j < n and text[j] != c:
                j += 1
            i = j
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        elif c == sep and depth == 0:
            parts.append(text[last:i])
            last = i + 1
        i += 1
    parts.append(text[last:])
    return [p.strip() for p in parts if p.strip()]


_NOT_COLUMN = r"(?!(?:CONSTRAINT|CHECK|FOREIGN|PRIMARY|UNIQUE|EXCLUDE)\b)"


def _raw_sql(sql, at, ctx, add, in_tx, state, created):
    s = re.sub(r"--[^\n]*", " ", sql)
    s = re.sub(r"\s+", " ", s).strip()
    up = s.upper()
    if re.match(r"SET\s+(LOCAL\s+|SESSION\s+)?LOCK_TIMEOUT", up):
        return

    def heavy():
        state["lock_heavy"] = True
        if state["first_heavy"] is None or at < state["first_heavy"]:
            state["first_heavy"] = at

    m = re.match(r"CREATE\s+(?:UNIQUE\s+)?INDEX\s+(CONCURRENTLY\s+)?(?:IF\s+NOT\s+EXISTS\s+)?(?:(?!ON\b)%s\s+)?ON\s+(?:ONLY\s+)?%s" % (_IDENT, _QNAME), s, re.I)
    if m:
        t = bare(m.group(2))
        if t in created:
            return
        state["alter"] = True
        if m.group(1):
            if in_tx:
                _emit(ctx, add, "LS-02", at, t, "CREATE INDEX CONCURRENTLY inside the migration transaction fails.",
                      "Set public $withinTransaction = false; on the migration class.")
        else:
            _emit(ctx, add, "LS-03", at, t, "CREATE INDEX on '%s' without CONCURRENTLY blocks writes." % t,
                  "Use CREATE INDEX CONCURRENTLY and set public $withinTransaction = false;")
            heavy()
        return
    m = re.match(r"DROP\s+INDEX\s+(CONCURRENTLY\s+)?", up)
    if m:
        state["alter"] = True
        if m.group(1):
            if in_tx:
                _emit(ctx, add, "LS-02", at, None, "DROP INDEX CONCURRENTLY inside the migration transaction fails.",
                      "Set public $withinTransaction = false; on the migration class.")
        else:
            _emit(ctx, add, "LS-11", at, None, "DROP INDEX without CONCURRENTLY takes ACCESS EXCLUSIVE.")
            heavy()
        return
    m = re.match(r"ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:ONLY\s+)?%s\s+(.*)$" % _QNAME, s, re.I)
    if not m:
        drop = re.match(r"DROP\s+TABLE\s+(?:IF\s+EXISTS\s+)?(.*)", s, re.I)
        if drop:
            for name in _split_top(drop.group(1), ","):
                table = re.match(_QNAME, name)
                if table:
                    ctx.checks.pop(sql_name(table.group(1)), None)
            _emit(ctx, add, "LS-10", at, None, "DROP TABLE removes a table running code may still use.")
        return
    table = sql_name(m.group(1))
    t = bare(m.group(1))
    if t in created:
        return
    actions = _split_top(m.group(2), ",")
    checks = ctx.checks.get(table, {})
    for action in actions:
        drop = _DROP_CHECK.match(action)
        if drop:
            checks.pop(sql_name(drop.group(1)), None)
        elif re.match(r"(?:RENAME|SET\s+SCHEMA|DROP\s+(?!CONSTRAINT\b))", action, re.I):
            checks.clear()
    proven = {column for column, valid in checks.values() if valid}
    for action in actions:
        _alter_action(action, at, t, ctx, add, in_tx, state, heavy, proven)
    # Proof must exist before this statement and survive any drops in it.
    for action in actions:
        check = _ADD_CHECK.fullmatch(action)
        validate = _VALIDATE_CHECK.fullmatch(action)
        if check:
            checks[sql_name(check.group(1))] = (sql_name(check.group(2)), not check.group(3))
        elif validate:
            name = sql_name(validate.group(1))
            if name in checks:
                checks[name] = (checks[name][0], True)
    if checks:
        ctx.checks[table] = checks
    else:
        ctx.checks.pop(table, None)


def _alter_action(action, at, t, ctx, add, in_tx, state, heavy, proven):
    state["alter"] = True
    au = action.upper()
    plain = re.sub(r"'(?:[^']|'')*'", "''", action)   # string literals are not SQL
    if re.match(r"VALIDATE\s+CONSTRAINT\b", au):
        state["validate"] = True
        return
    heavy()
    m = re.match(r"ALTER\s+(?:COLUMN\s+)?(%s)\s+SET\s+NOT\s+NULL\b" % _IDENT, action, re.I)
    if m:
        if not (ctx.pg is not None and ctx.pg >= 12 and sql_name(m.group(1)) in proven):
            _emit(ctx, add, "LS-07", at, t, "SET NOT NULL on '%s' scans the table under ACCESS EXCLUSIVE." % t)
        return
    if re.match(r"ADD\s+(?:CONSTRAINT\s+%s\s+)?(?:FOREIGN\s+KEY|CHECK)\b" % _IDENT, au) or (re.match(r"ADD\s+(?:COLUMN\s+)?", au) and "REFERENCES" in au and not re.match(r"ADD\s+CONSTRAINT", au)):
        if re.search(r"\bNOT\s+VALID\s*$", au):
            state["ntvalid"] = True
        else:
            _emit(ctx, add, "LS-08", at, t, "Constraint added to '%s' without NOT VALID validates every row under a strong lock." % t)
        return
    if re.match(r"ALTER\s+(?:COLUMN\s+)?%s\s+(?:SET\s+DATA\s+)?TYPE\b" % _IDENT, au):
        _emit(ctx, add, "LS-06", at, t, "ALTER COLUMN TYPE on '%s' may rewrite the table." % t)
        return
    if re.match(r"ADD\s+(?:CONSTRAINT\s+%s\s+)?(?:UNIQUE|PRIMARY\s+KEY)\b" % _IDENT, au) and "USING INDEX" not in au:
        _emit(ctx, add, "LS-03", at, t, "ADD UNIQUE or PRIMARY KEY on '%s' builds an index under a write-blocking lock." % t,
              "CREATE UNIQUE INDEX CONCURRENTLY first, then ADD CONSTRAINT ... USING INDEX.")
        return
    if re.match(r"DROP\s+CONSTRAINT\b", au):
        _emit(ctx, add, "LS-11", at, t, "DROP CONSTRAINT on '%s' takes ACCESS EXCLUSIVE." % t,
              "Set lock_timeout and keep the lock short.")
        return
    if au.startswith("RENAME CONSTRAINT"):
        return
    if au.startswith("RENAME"):
        _emit(ctx, add, "LS-09", at, t, "RENAME on '%s' breaks code that still uses the old name." % t)
        return
    if re.match(r"DROP\s+(?:COLUMN\s+)?(?!CONSTRAINT\b)", au):
        _emit(ctx, add, "LS-10", at, t, "DROP COLUMN on '%s' removes data running code may still read." % t)
        return
    if re.match(r"ADD\s+(?:COLUMN\s+)?(?:IF\s+NOT\s+EXISTS\s+)?%s%s\s+\S" % (_NOT_COLUMN, _IDENT), au):
        pu = plain.upper()
        virtual = bool(re.search(r"\bGENERATED\b.*\bVIRTUAL\b", pu))
        if VOLATILE.search(plain) or re.search(r"\bSERIAL\b|\bBIGSERIAL\b|\bSMALLSERIAL\b", pu) or (re.search(r"\bGENERATED\b", pu) and not virtual):
            _emit(ctx, add, "LS-05", at, t, "ADD COLUMN on '%s' uses a volatile default, serial, identity or stored generated column and rewrites the table." % t)
        elif ctx.pg is not None and ctx.pg < 11 and re.search(r"\bDEFAULT\b", pu):
            _emit(ctx, add, "LS-05", at, t, "On PostgreSQL %d a default on ADD COLUMN rewrites the table (fast defaults arrived in 11)." % ctx.pg)
        elif re.search(r"\bNOT\s+NULL\b", pu) and not re.search(r"\bDEFAULT\b", pu):
            _emit(ctx, add, "LS-04", at, t, "ADD COLUMN ... NOT NULL without a default fails once '%s' has rows." % t)


def detect_laravel(paths, project_root=None):
    root = os.path.abspath(project_root) if project_root else None
    for p in paths:
        if os.path.isdir(p):
            scan_directory(p)
        d = os.path.abspath(p if os.path.isdir(p) else os.path.dirname(p))
        boundary = root if root and (d == root or d.startswith(root.rstrip(os.sep) + os.sep)) else None
        if boundary is None:
            boundary = d
            candidate = d
            while not os.path.exists(os.path.join(candidate, ".git")):
                parent = os.path.dirname(candidate)
                if parent == candidate:
                    break
                candidate = parent
            else:
                boundary = candidate
        while True:
            for name in ("composer.lock", "composer.json"):
                f = os.path.join(d, name)
                if os.path.isfile(f):
                    try:
                        data = json.loads(read_input(f, MAX_METADATA_BYTES, directory=os.path.realpath(d)))
                    except InputError:
                        raise
                    except (OSError, ValueError):
                        continue
                    if not isinstance(data, dict):
                        continue
                    if name == "composer.lock":
                        for pkg in data.get("packages", []) if isinstance(data.get("packages"), list) else []:
                            if isinstance(pkg, dict) and pkg.get("name") == "laravel/framework":
                                v = parse_version(pkg.get("version", ""))
                                if v:
                                    return v
                    else:
                        req = data.get("require")
                        v = parse_version(req.get("laravel/framework", "")) if isinstance(req, dict) else None
                        if v:
                            return v
            parent = os.path.dirname(d)
            if d == boundary or parent == d or os.path.exists(os.path.join(d, ".git")):
                break
            d = parent
    return None


def parse_version(text):
    m = re.search(r"(\d+)(?:\.(\d+))?", str(text))
    return (int(m.group(1)), int(m.group(2) or 0)) if m else None


def collect(paths):
    files = {}
    for p in paths:
        if os.path.isdir(p):
            directory = scan_directory(p)
            for root, dirs, names in os.walk(p):
                dirs.sort()
                for name in dirs[:]:
                    child = os.path.join(root, name)
                    target = contained_path(child, directory)
                    if os.path.normcase(target) != os.path.normcase(os.path.join(os.path.realpath(root), name)):
                        dirs.remove(name)
                for name in names:
                    if name.endswith((".php", ".sql")):
                        files[os.path.join(root, name)] = directory
        elif os.path.isfile(p):
            files[p] = os.path.realpath(os.path.dirname(p))
        else:
            raise ValueError("no such file or directory: %s" % p)
    return sorted(files.items(), key=lambda item: (os.path.basename(item[0]), item[0]))


def run_check(paths, pg=15, laravel=None, small=(), ignore=()):
    ctx = Context(pg, laravel, small, ignore)
    results, scanned = [], 0
    for f, directory in collect(paths):
        text = read_input(f, MAX_MIGRATION_BYTES, errors="replace", directory=directory)
        scanned += 1
        if f.endswith(".sql"):
            found, waivers = analyze_sql_file(f, text, ctx)
        else:
            found, waivers = analyze_source(f, text, ctx)
        for w in waivers:
            if not w["reason"] and "LS-00" not in ctx.ignore:
                found.append(Finding("LS-00", f, w["line"], None, "Waiver for %s has no reason." % w["rule"], DOCS["LS-00"]))
        keep = []
        for fi in found:
            hit = False
            for w in waivers:
                if w["rule"] != fi.rule or not w["reason"]:
                    continue
                if w["file_wide"] or 0 <= fi.line - w["line"] <= 1:
                    hit = True
            if not hit:
                keep.append(fi)
        results += keep
    results.sort(key=lambda x: (x.file, x.line, x.rule))
    return results, scanned


def render_text(results, scanned):
    lines = []
    for f in results:
        lines.append("%s %s %s:%d%s" % (f.severity.upper(), f.rule, f.file, f.line, " [%s]" % f.table if f.table else ""))
        lines.append("  %s" % f.message)
        if f.fix:
            lines.append("  Fix: %s" % f.fix)
    errors = sum(1 for f in results if f.severity == "error")
    warns = len(results) - errors
    lines.append("ddlgate: %d file(s) scanned, %d error(s), %d warning(s)" % (scanned, errors, warns))
    return "\n".join(lines)


def load_config(path):
    if not path:
        return {}
    data = json.loads(read_input(path, MAX_METADATA_BYTES, directory=os.path.realpath(os.path.dirname(path))))
    if not isinstance(data, dict):
        raise ValueError("config must be a JSON object")
    for key in ("small_tables", "ignore"):
        if key in data and not (isinstance(data[key], list) and all(isinstance(x, str) for x in data[key])):
            raise ValueError("config %s must be a list of strings" % key)
    if "pg_version" in data and (isinstance(data["pg_version"], bool) or not isinstance(data["pg_version"], int)):
        raise ValueError("config pg_version must be an integer such as 15")
    if "laravel_version" in data and not isinstance(data["laravel_version"], str):
        raise ValueError("config laravel_version must be a string such as \"12.23\"")
    return data


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            if _stream.isatty():
                _stream.reconfigure(errors="backslashreplace")
            else:  # pipes and files: always UTF-8, so Arabic reads the same everywhere
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("paths", nargs="*")
    c.add_argument("--pg-version", type=int)
    c.add_argument("--laravel-version")
    c.add_argument("--config")
    c.add_argument("--format", choices=("text", "json"), default="text")
    c.add_argument("--fail-on", choices=("error", "warn", "never"), default="error")
    sub.add_parser("rules")
    e = sub.add_parser("explain")
    e.add_argument("rule")
    args = ap.parse_args(argv)

    if args.cmd == "rules":
        for rid, (sev, title) in RULES.items():
            print("%s  %-5s  %s" % (rid, sev, title))
        return 0
    if args.cmd == "explain":
        rid = args.rule.upper()
        if rid not in RULES:
            print("unknown rule %s" % args.rule, file=sys.stderr)
            return 2
        print("%s (%s): %s\n\n%s" % (rid, RULES[rid][0], RULES[rid][1], DOCS[rid]))
        return 0

    try:
        cfg = load_config(args.config)
        paths = args.paths or ["database/migrations"]
        pg = args.pg_version if args.pg_version is not None else cfg.get("pg_version", 15)
        lv = parse_version(args.laravel_version) if args.laravel_version else (
            parse_version(cfg["laravel_version"]) if cfg.get("laravel_version") else detect_laravel(
                paths, os.path.dirname(os.path.abspath(args.config)) if args.config else os.getcwd()))
        results, scanned = run_check(paths, pg, lv, cfg.get("small_tables", []), cfg.get("ignore", []))
    except (ValueError, OSError) as exc:
        print("ddlgate: %s" % exc, file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps({"version": VERSION, "files_scanned": scanned, "pg_version": pg,
                          "laravel_version": ("%d.%d" % lv) if lv else None,
                          "findings": [f.as_dict() for f in results]}, indent=2, ensure_ascii=False))
    else:
        print(render_text(results, scanned))
    limit = {"error": ("error",), "warn": ("error", "warn"), "never": ()}[args.fail_on]
    return 1 if any(f.severity in limit for f in results) else 0


if __name__ == "__main__":
    sys.exit(main())
