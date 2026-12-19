#
# Copyright (C) 2026 Genius Dynamics
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""Shared configuration model of the NS8 OpenSEO module.

Non-secret settings live in the NS8 module environment (state/environment,
mirrored into Redis by the agent). Credentials and the object-storage keys
live only in state/passwords.env with mode 0600. The container environment
files (state/storage.env, state/runtime.env, state/init.env) are generated
from those two sources and are not backed up.

Only the Python standard library is used; the code is compatible with the
Python 3.9 interpreter of Rocky Linux 9 nodes.
"""

import os
import re
import secrets
import tempfile
from pathlib import Path

DEFAULT_AUTH_MODE = "password"
AUTH_MODES = ("password", "local_noauth")
DEFAULT_HOSTNAME = "openseo.example.org"

# state/environment keys (non-secret), NS8 name -> default
ENV_DEFAULTS = {
    "TRAEFIK_HOST": "",
    "TRAEFIK_HTTP2HTTPS": "True",
    "TRAEFIK_LETS_ENCRYPT": "False",
    "AUTH_MODE": DEFAULT_AUTH_MODE,
    "GOOGLE_CLIENT_ID": "",
    "OPENROUTER_BASE_URL": "",
    "OPENROUTER_MODEL": "",
    "SERP_PROVIDER": "",
}

# state/passwords.env keys written from the UI field of the same lowercase name
SECRET_ENV_NAMES = {
    "dataforseo_api_key": "DATAFORSEO_API_KEY",
    "treg_api_token": "TREG_API_TOKEN",
    "openrouter_api_key": "OPENROUTER_API_KEY",
    "google_client_secret": "GOOGLE_CLIENT_SECRET",
    "context_api_key": "CONTEXT_API_KEY",
    "google_maps_api_key": "GOOGLE_MAPS_API_KEY",
    "crawler_access_secret": "CRAWLER_ACCESS_SECRET",
    "cloro_api_key": "CLORO_API_KEY",
}

# Generated once and preserved afterwards
STORAGE_ACCESS_KEY = "STORAGE_ACCESS_KEY"
STORAGE_SECRET_KEY = "STORAGE_SECRET_KEY"

S3_BUCKET = "openseo"
S3_REGION = "us-east-1"

CONTAINER_ENV_FILES = ("storage.env", "runtime.env", "init.env")

_HOST_RE = re.compile(r"^(?=.{1,253}$)([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z0-9-]{2,63}$")
_URL_RE = re.compile(r"^https?://[^\s]+$")


def state_dir(base=None):
    if base is not None:
        return Path(base)
    return Path(os.environ.get("AGENT_STATE_DIR") or os.getcwd())


def read_envfile(path):
    """Parse a KEY=VALUE env file (same semantics as agent.read_envfile)."""
    env = {}
    path = Path(path)
    if not path.exists():
        return env
    with path.open("r", encoding="utf-8", errors="replace") as fp:
        for line in fp:
            record = line.rstrip("\r\n")
            if not record or record.lstrip().startswith("#"):
                continue
            if "=" not in record:
                continue
            key, value = record.split("=", 1)
            env[key.strip()] = value
    return env


def write_private_text(path, payload):
    """Atomically write text to a file with mode 0600."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", dir=str(path.parent))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fp:
            fp.write(payload)
            fp.flush()
            os.fsync(fp.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    os.chmod(path, 0o600)


def write_envfile(path, envmap):
    entries = [str(k) + "=" + str(v) for k, v in sorted(envmap.items())]
    write_private_text(path, "\n".join(entries) + ("\n" if entries else ""))


def load_environment(base=None):
    return read_envfile(state_dir(base) / "environment")


def load_secrets(base=None):
    return read_envfile(state_dir(base) / "passwords.env")


def ensure_secrets_file(base=None):
    path = state_dir(base) / "passwords.env"
    if not path.exists():
        write_envfile(path, {})
    os.chmod(path, 0o600)
    return path


def ensure_storage_keys(secrets_map):
    """Generate the RustFS/S3 credentials once, preserving existing ones."""
    changed = False
    if not str(secrets_map.get(STORAGE_ACCESS_KEY) or "").strip():
        secrets_map[STORAGE_ACCESS_KEY] = "openseo"
        changed = True
    if not str(secrets_map.get(STORAGE_SECRET_KEY) or "").strip():
        secrets_map[STORAGE_SECRET_KEY] = secrets.token_hex(32)
        changed = True
    return changed


def as_bool(value, default=False):
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    raw = str(value).strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return default


def validate_host(host):
    text = str(host or "").strip().lower().rstrip(".")
    if not text:
        return "", "host_required"
    if not _HOST_RE.match(text):
        return text, "host_format"
    return text, None


def public_host(host):
    return str(host or "").strip().lower().rstrip(".")


def better_auth_url(host):
    """OpenSEO requires HTTPS except on loopback (configure.mjs check)."""
    host = public_host(host)
    if not host:
        return ""
    return "https://" + host


def clean_secret(value):
    return str(value or "").strip()


def build_config(request, current_env, current_secrets):
    """Merge a configure-module request over the saved state and validate it.

    Returns a dict with errors, env_updates, secrets (full merged map) and
    changed flags. Absent fields keep their saved value; an empty secret
    input keeps the saved secret. Error records never contain secrets.
    """
    request = request if isinstance(request, dict) else {}
    current_env = current_env or {}
    current_secrets = dict(current_secrets or {})
    errors = []
    seen = set()

    def add_error(field, code, value=""):
        if (field, code) in seen:
            return
        seen.add((field, code))
        errors.append({
            "field": field,
            "parameter": field,
            "value": str(value)[:255],
            "error": code,
        })

    def pick(key, env_name, default):
        if key in request and request[key] is not None:
            return request[key]
        return current_env.get(env_name, default)

    raw_host = request.get("host") if "host" in request else current_env.get("TRAEFIK_HOST", "")
    host, host_err = validate_host(raw_host)
    if host_err:
        add_error("host", host_err, raw_host)

    h2hs = as_bool(pick("http2https", "TRAEFIK_HTTP2HTTPS", True), True)
    lets_encrypt = as_bool(pick("lets_encrypt", "TRAEFIK_LETS_ENCRYPT", False), False)

    auth_mode = str(pick("auth_mode", "AUTH_MODE", DEFAULT_AUTH_MODE) or "").strip().lower()
    if auth_mode not in AUTH_MODES:
        add_error("auth_mode", "invalid_auth_mode", auth_mode[:32])
        auth_mode = DEFAULT_AUTH_MODE

    google_client_id = str(pick("google_client_id", "GOOGLE_CLIENT_ID", "") or "").strip()
    openrouter_base_url = str(pick("openrouter_base_url", "OPENROUTER_BASE_URL", "") or "").strip()
    openrouter_model = str(pick("openrouter_model", "OPENROUTER_MODEL", "") or "").strip()
    serp_provider = str(pick("serp_provider", "SERP_PROVIDER", "") or "").strip()

    if openrouter_base_url and not _URL_RE.match(openrouter_base_url):
        add_error("openrouter_base_url", "invalid_url", openrouter_base_url[:255])
    if openrouter_model and len(openrouter_model) > 255:
        add_error("openrouter_model", "invalid_model", openrouter_model[:255])
    if serp_provider and not re.match(r"^[a-z0-9][a-z0-9_-]{0,31}$", serp_provider):
        add_error("serp_provider", "invalid_serp_provider", serp_provider[:32])

    # Secrets: a blank input keeps the saved value. clear_secrets removes
    # saved values explicitly (the UI shows a "remove" checkbox for them).
    clear_secrets = request.get("clear_secrets") or []
    if not isinstance(clear_secrets, list):
        clear_secrets = []
    clear_secrets = {str(x) for x in clear_secrets}
    for field, env_name in SECRET_ENV_NAMES.items():
        if field in clear_secrets:
            current_secrets.pop(env_name, None)
            continue
        if field not in request:
            continue
        given = clean_secret(request.get(field))
        if given:
            current_secrets[env_name] = given

    if google_client_id and not current_secrets.get("GOOGLE_CLIENT_SECRET"):
        add_error("google_client_secret", "google_client_secret_required")
    if current_secrets.get("GOOGLE_CLIENT_SECRET") and not google_client_id:
        add_error("google_client_id", "google_client_id_required")

    crawler_secret = clean_secret(current_secrets.get("CRAWLER_ACCESS_SECRET"))
    if crawler_secret and len(crawler_secret) < 32:
        add_error("crawler_access_secret", "crawler_secret_too_short")

    ensure_storage_keys(current_secrets)

    env_updates = {
        "TRAEFIK_HOST": host,
        "TRAEFIK_HTTP2HTTPS": "True" if h2hs else "False",
        "TRAEFIK_LETS_ENCRYPT": "True" if lets_encrypt else "False",
        "AUTH_MODE": auth_mode,
        "GOOGLE_CLIENT_ID": google_client_id,
        "OPENROUTER_BASE_URL": openrouter_base_url,
        "OPENROUTER_MODEL": openrouter_model,
        "SERP_PROVIDER": serp_provider,
    }
    return {
        "errors": errors,
        "env_updates": env_updates,
        "secrets": current_secrets,
    }


def public_config(env, secrets_map):
    """Non-secret settings plus boolean flags, for get-configuration/UI."""
    env = env or {}
    secrets_map = secrets_map or {}
    host = public_host(env.get("TRAEFIK_HOST", ""))
    auth_mode = str(env.get("AUTH_MODE") or DEFAULT_AUTH_MODE).strip().lower()
    if auth_mode not in AUTH_MODES:
        auth_mode = DEFAULT_AUTH_MODE
    config = {
        "host": host,
        "lets_encrypt": as_bool(env.get("TRAEFIK_LETS_ENCRYPT"), False),
        "http2https": as_bool(env.get("TRAEFIK_HTTP2HTTPS"), True),
        "auth_mode": auth_mode,
        "google_client_id": str(env.get("GOOGLE_CLIENT_ID") or ""),
        "openrouter_base_url": str(env.get("OPENROUTER_BASE_URL") or ""),
        "openrouter_model": str(env.get("OPENROUTER_MODEL") or ""),
        "serp_provider": str(env.get("SERP_PROVIDER") or ""),
        "configured": bool(host),
    }
    for field, env_name in SECRET_ENV_NAMES.items():
        config["has_" + field] = bool(clean_secret(secrets_map.get(env_name)))
    return config


def container_environments(env, secrets_map):
    """Build the env maps of the storage, runtime and init containers."""
    env = env or {}
    secrets_map = secrets_map or {}
    access = str(secrets_map.get(STORAGE_ACCESS_KEY) or "")
    secret = str(secrets_map.get(STORAGE_SECRET_KEY) or "")
    storage_env = {
        "RUSTFS_ACCESS_KEY": access,
        "RUSTFS_SECRET_KEY": secret,
    }
    s3_env = {
        "CELLD_BUCKET": S3_BUCKET,
        "S3_ENDPOINT": "http://storage:9000",
        "AWS_REGION": S3_REGION,
        "AWS_ACCESS_KEY_ID": access,
        "AWS_SECRET_ACCESS_KEY": secret,
    }
    runtime_env = dict(s3_env)
    runtime_env.update({
        "CELLD_MAX_RSS_MB": "1536",
        "CELLD_MAX_RESIDENT_CELLS": "64",
        "CELLD_V8_HEAP_LIMIT_MB": "256",
        "CELLD_MAX_REQUEST_BODY_BYTES": "33554432",
        "RUST_LOG": "warn,cell_console=info",
    })
    init_env = dict(s3_env)
    init_env.update({
        "AUTH_MODE": str(env.get("AUTH_MODE") or DEFAULT_AUTH_MODE),
        "BETTER_AUTH_URL": better_auth_url(env.get("TRAEFIK_HOST", "")),
        "DATAFORSEO_API_KEY": str(secrets_map.get("DATAFORSEO_API_KEY") or ""),
        "TREG_API_TOKEN": str(secrets_map.get("TREG_API_TOKEN") or ""),
        "CLORO_API_KEY": str(secrets_map.get("CLORO_API_KEY") or ""),
        "SERP_PROVIDER": str(env.get("SERP_PROVIDER") or ""),
        "CONTEXT_API_KEY": str(secrets_map.get("CONTEXT_API_KEY") or ""),
        "OPENROUTER_API_KEY": str(secrets_map.get("OPENROUTER_API_KEY") or ""),
        "OPENROUTER_BASE_URL": str(env.get("OPENROUTER_BASE_URL") or ""),
        "OPENROUTER_MODEL": str(env.get("OPENROUTER_MODEL") or ""),
        "GOOGLE_CLIENT_ID": str(env.get("GOOGLE_CLIENT_ID") or ""),
        "GOOGLE_CLIENT_SECRET": str(secrets_map.get("GOOGLE_CLIENT_SECRET") or ""),
        "GOOGLE_MAPS_API_KEY": str(secrets_map.get("GOOGLE_MAPS_API_KEY") or ""),
        "CRAWLER_ACCESS_SECRET": str(secrets_map.get("CRAWLER_ACCESS_SECRET") or ""),
    })
    return {
        "storage.env": storage_env,
        "runtime.env": runtime_env,
        "init.env": init_env,
    }


def render_container_envfiles(base=None):
    """Regenerate the container env files; returns the written paths."""
    base = state_dir(base)
    env = load_environment(base)
    secrets_map = load_secrets(base)
    ensure_storage_keys(secrets_map)
    written = []
    for name, mapping in container_environments(env, secrets_map).items():
        path = base / name
        write_envfile(path, mapping)
        written.append(path)
    return written
