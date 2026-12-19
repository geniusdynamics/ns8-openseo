#!/usr/bin/env python3

#
# Copyright (C) 2026 Genius Dynamics
# SPDX-License-Identifier: GPL-3.0-or-later
#

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "imageroot" / "pypkg"))

import openseo_conf as conf  # noqa: E402

PEM = "-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----\n"


class UrlAndHostTests(unittest.TestCase):
    def test_host_validation(self):
        self.assertEqual(conf.validate_host("Seo.Example.org."), ("seo.example.org", None))
        self.assertEqual(conf.validate_host("   ")[1], "host_required")
        self.assertEqual(conf.validate_host("nodot")[1], "host_format")
        self.assertEqual(conf.validate_host("bad host.example.org")[1], "host_format")
        self.assertEqual(conf.better_auth_url("seo.example.org"), "https://seo.example.org")
        self.assertEqual(conf.better_auth_url(""), "")

    def test_envfile_roundtrip_is_0600(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "passwords.env"
            conf.write_envfile(path, {"A": "1", "B": "two words"})
            self.assertEqual(oct(os.stat(path).st_mode & 0o777), "0o600")
            self.assertEqual(conf.read_envfile(path), {"A": "1", "B": "two words"})


class BuildConfigTests(unittest.TestCase):
    def test_first_configuration_generates_storage_keys(self):
        result = conf.build_config({
            "host": "seo.example.org",
            "lets_encrypt": True,
            "http2https": True,
            "auth_mode": "password",
        }, {}, {})
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["env_updates"]["TRAEFIK_HOST"], "seo.example.org")
        self.assertEqual(result["env_updates"]["TRAEFIK_LETS_ENCRYPT"], "True")
        self.assertEqual(result["env_updates"]["AUTH_MODE"], "password")
        self.assertEqual(result["secrets"]["STORAGE_ACCESS_KEY"], "openseo")
        self.assertGreaterEqual(len(result["secrets"]["STORAGE_SECRET_KEY"]), 32)

        # Keys are preserved on the next save
        again = conf.build_config({"host": "seo.example.org"}, result["env_updates"], result["secrets"])
        self.assertEqual(again["secrets"]["STORAGE_SECRET_KEY"], result["secrets"]["STORAGE_SECRET_KEY"])

    def test_validation_errors_never_contain_secrets(self):
        result = conf.build_config({
            "host": "",
            "auth_mode": "nope",
            "openrouter_base_url": "not a url",
            "serp_provider": "Bad Provider",
        }, {}, {})
        codes = {e["field"]: e["error"] for e in result["errors"]}
        self.assertEqual(codes["host"], "host_required")
        self.assertEqual(codes["auth_mode"], "invalid_auth_mode")
        self.assertEqual(codes["openrouter_base_url"], "invalid_url")
        self.assertEqual(codes["serp_provider"], "invalid_serp_provider")

    def test_blank_secret_keeps_saved_and_clear_removes(self):
        saved = {"DATAFORSEO_API_KEY": "saved-key", "TREG_API_TOKEN": "saved-treg"}
        kept = conf.build_config({"host": "seo.example.org", "dataforseo_api_key": ""}, {}, saved)
        self.assertEqual(kept["secrets"]["DATAFORSEO_API_KEY"], "saved-key")
        cleared = conf.build_config({
            "host": "seo.example.org",
            "clear_secrets": ["dataforseo_api_key"],
        }, {}, saved)
        self.assertNotIn("DATAFORSEO_API_KEY", cleared["secrets"])
        self.assertEqual(cleared["secrets"]["TREG_API_TOKEN"], "saved-treg")
        replaced = conf.build_config({
            "host": "seo.example.org",
            "dataforseo_api_key": "new-key",
        }, {}, saved)
        self.assertEqual(replaced["secrets"]["DATAFORSEO_API_KEY"], "new-key")

    def test_google_pair_and_crawler_secret(self):
        pair = conf.build_config({
            "host": "seo.example.org",
            "google_client_id": "client-id",
        }, {}, {})
        self.assertEqual(pair["errors"][0]["field"], "google_client_secret")

        short = conf.build_config({
            "host": "seo.example.org",
            "crawler_access_secret": "short",
        }, {}, {})
        self.assertEqual(short["errors"][0]["error"], "crawler_secret_too_short")

    def test_absent_fields_keep_saved_values(self):
        env = {
            "TRAEFIK_HOST": "saved.example.org",
            "TRAEFIK_HTTP2HTTPS": "False",
            "AUTH_MODE": "local_noauth",
            "OPENROUTER_MODEL": "saved-model",
        }
        result = conf.build_config({"host": "saved.example.org"}, env, {})
        self.assertEqual(result["env_updates"]["TRAEFIK_HOST"], "saved.example.org")
        self.assertEqual(result["env_updates"]["TRAEFIK_HTTP2HTTPS"], "False")
        self.assertEqual(result["env_updates"]["AUTH_MODE"], "local_noauth")
        self.assertEqual(result["env_updates"]["OPENROUTER_MODEL"], "saved-model")


class PublicConfigTests(unittest.TestCase):
    def test_flags_never_expose_values(self):
        env = {
            "TRAEFIK_HOST": "seo.example.org",
            "TRAEFIK_LETS_ENCRYPT": "True",
            "AUTH_MODE": "app-not-valid",
        }
        secrets_map = {
            "DATAFORSEO_API_KEY": "secret-dfs",
            "GOOGLE_CLIENT_SECRET": "secret-google",
            "GITHUB_PAT": "not-ours",
        }
        config = conf.public_config(env, secrets_map)
        self.assertEqual(config["host"], "seo.example.org")
        self.assertTrue(config["lets_encrypt"])
        self.assertTrue(config["http2https"])
        self.assertEqual(config["auth_mode"], "password")  # fallback
        self.assertTrue(config["has_dataforseo_api_key"])
        self.assertTrue(config["has_google_client_secret"])
        self.assertFalse(config["has_openrouter_api_key"])
        self.assertTrue(config["configured"])
        self.assertNotIn("secret-dfs", repr(config))
        self.assertNotIn("secret-google", repr(config))


class ContainerEnvTests(unittest.TestCase):
    def test_container_env_maps(self):
        env = {
            "TRAEFIK_HOST": "seo.example.org",
            "AUTH_MODE": "password",
            "OPENROUTER_MODEL": "model-x",
            "SERP_PROVIDER": "cloro",
            "GOOGLE_CLIENT_ID": "gid",
        }
        secrets_map = {
            "STORAGE_ACCESS_KEY": "ak",
            "STORAGE_SECRET_KEY": "sk",
            "DATAFORSEO_API_KEY": "dfs",
            "GOOGLE_CLIENT_SECRET": "gs",
            "OPENROUTER_API_KEY": "or",
        }
        maps = conf.container_environments(env, secrets_map)
        self.assertEqual(maps["storage.env"], {"RUSTFS_ACCESS_KEY": "ak", "RUSTFS_SECRET_KEY": "sk"})
        self.assertEqual(maps["runtime.env"]["S3_ENDPOINT"], "http://storage:9000")
        self.assertEqual(maps["runtime.env"]["AWS_ACCESS_KEY_ID"], "ak")
        self.assertEqual(maps["runtime.env"]["CELLD_BUCKET"], "openseo")
        init = maps["init.env"]
        self.assertEqual(init["BETTER_AUTH_URL"], "https://seo.example.org")
        self.assertEqual(init["AUTH_MODE"], "password")
        self.assertEqual(init["DATAFORSEO_API_KEY"], "dfs")
        self.assertEqual(init["GOOGLE_CLIENT_SECRET"], "gs")
        self.assertEqual(init["OPENROUTER_MODEL"], "model-x")
        self.assertEqual(init["SERP_PROVIDER"], "cloro")

    def test_render_writes_private_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            conf.write_envfile(base / "environment", {
                "TRAEFIK_HOST": "seo.example.org",
                "AUTH_MODE": "local_noauth",
            })
            conf.write_envfile(base / "passwords.env", {"STORAGE_SECRET_KEY": "s3cr3t"})
            paths = conf.render_container_envfiles(base)
            names = sorted(p.name for p in paths)
            self.assertEqual(names, ["init.env", "runtime.env", "storage.env"])
            for path in paths:
                self.assertEqual(oct(os.stat(path).st_mode & 0o777), "0o600")
            self.assertIn("s3cr3t", (base / "storage.env").read_text())
            self.assertIn("AUTH_MODE=local_noauth", (base / "init.env").read_text())

# User-facing provider variables of every-app/open-seo compose.yaml and
# deploy/standalone/compose.yaml. AUTH_MODE, host and Traefik settings are
# handled by the dedicated form fields, while STORAGE_*/RUSTFS_*/AWS_*/CELLD_*/
# S3_ENDPOINT/PORT/BETTER_AUTH_* are generated or fixed by the module.
UPSTREAM_PROVIDER_SECRETS = {
    "dataforseo_api_key",
    "treg_api_token",
    "cloro_api_key",
    "openrouter_api_key",
    "google_client_secret",
    "google_maps_api_key",
    "context_api_key",
    "crawler_access_secret",
}
UPSTREAM_PROVIDER_TEXT = {
    "serp_provider",
    "openrouter_base_url",
    "openrouter_model",
    "google_client_id",
}


class UpstreamSettingsCoverageTests(unittest.TestCase):
    def test_settings_page_lists_every_upstream_provider_option(self):
        page = (ROOT / "ui" / "src" / "views" / "Settings.vue").read_text()
        for key in sorted(UPSTREAM_PROVIDER_SECRETS | UPSTREAM_PROVIDER_TEXT):
            self.assertIn('key: "%s"' % key, page, "Settings.vue is missing %s" % key)

    def test_every_upstream_provider_secret_is_wired_in_the_backend(self):
        self.assertEqual(set(conf.SECRET_ENV_NAMES), UPSTREAM_PROVIDER_SECRETS)
        for key in UPSTREAM_PROVIDER_TEXT - {"google_client_id"}:
            self.assertIn(key.upper(), conf.ENV_DEFAULTS)
        self.assertIn("GOOGLE_CLIENT_ID", conf.ENV_DEFAULTS)


if __name__ == "__main__":
    unittest.main()
