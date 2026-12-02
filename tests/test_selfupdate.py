import json
import os
import zipfile

import pytest

from core.selfupdate import apply_self_patch_zip, check_self_update


def _make_patch_zip(zip_path, files: dict[str, bytes]):
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel, data in files.items():
            zf.writestr(rel, data)


def test_apply_self_patch_updates_root_and_internal_and_ignores_unsafe(tmp_path):
    app_dir = tmp_path / "StarRailToolbox"
    (app_dir / "web").mkdir(parents=True)
    (app_dir / "_internal" / "web").mkdir(parents=True)
    (app_dir / "module.json").write_text(json.dumps({"id": "toolbox", "version": "0.2.0"}), encoding="utf-8")
    (app_dir / "_internal" / "module.json").write_text(json.dumps({"id": "toolbox", "version": "0.2.0"}), encoding="utf-8")
    (app_dir / "web" / "index.html").write_text("old-html", encoding="utf-8")
    (app_dir / "_internal" / "web" / "index.html").write_text("old-html", encoding="utf-8")

    patch_zip = tmp_path / "StarRailToolbox-0.2.1-app-patch.zip"
    _make_patch_zip(
        patch_zip,
        {
            "module.json": json.dumps({"id": "toolbox", "version": "0.2.1"}).encode("utf-8"),
            "web/index.html": b"new-html-v021",
            "../evil.txt": b"should-be-ignored",
            "user_secret.json": b"should-be-ignored",
        },
    )

    res = apply_self_patch_zip(str(patch_zip), app_dir=str(app_dir))
    assert res["ok"] is True
    assert res["version"] == "0.2.1"
    assert res["needRestart"] is True
    assert (app_dir / "web" / "index.html").read_text(encoding="utf-8") == "new-html-v021"
    assert (app_dir / "_internal" / "web" / "index.html").read_text(encoding="utf-8") == "new-html-v021"
    assert json.loads((app_dir / "_internal" / "module.json").read_text(encoding="utf-8"))["version"] == "0.2.1"
    assert not (tmp_path / "evil.txt").exists()
    assert not (app_dir / "user_secret.json").exists()


def test_apply_self_patch_rolls_back_on_failure(tmp_path, monkeypatch):
    app_dir = tmp_path / "StarRailToolbox"
    (app_dir / "web").mkdir(parents=True)
    (app_dir / "module.json").write_text(json.dumps({"id": "toolbox", "version": "0.2.0"}), encoding="utf-8")
    (app_dir / "web" / "app.js").write_text("old-app-js", encoding="utf-8")

    patch_zip = tmp_path / "patch.zip"
    _make_patch_zip(
        patch_zip,
        {
            "module.json": json.dumps({"id": "toolbox", "version": "0.2.1"}).encode("utf-8"),
            "web/app.js": b"new-app-js",
            "web/new_file.js": b"brand-new",
        },
    )

    real_replace = os.replace
    calls = {"n": 0}

    def flaky_replace(src, dst):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError("模拟磁盘写入失败")
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", flaky_replace)

    with pytest.raises(OSError, match="模拟磁盘写入失败"):
        apply_self_patch_zip(str(patch_zip), app_dir=str(app_dir))

    # 校验自动回滚：旧文件恢复原状，新建文件不存在
    assert json.loads((app_dir / "module.json").read_text(encoding="utf-8"))["version"] == "0.2.0"
    assert (app_dir / "web" / "app.js").read_text(encoding="utf-8") == "old-app-js"
    assert not (app_dir / "web" / "new_file.js").exists()


def test_apply_self_patch_blocks_git_dev_repo(tmp_path):
    app_dir = tmp_path / "StarRailToolbox"
    (app_dir / ".git").mkdir(parents=True)
    patch_zip = tmp_path / "patch.zip"
    _make_patch_zip(patch_zip, {"module.json": b'{"version":"0.2.1"}'})

    with pytest.raises(RuntimeError, match=r"\.git"):
        apply_self_patch_zip(str(patch_zip), app_dir=str(app_dir))


def test_check_self_update_parses_patch_and_version(tmp_path, monkeypatch):
    app_dir = tmp_path / "StarRailToolbox"
    app_dir.mkdir()
    (app_dir / "module.json").write_text(
        json.dumps({"id": "toolbox", "version": "0.2.0", "repo": "MingShengZouZu/StarRailToolbox"}),
        encoding="utf-8",
    )

    fake_release = {
        "tag_name": "v0.3.0",
        "html_url": "https://github.com/MingShengZouZu/StarRailToolbox/releases/tag/v0.3.0",
        "body": "全新版本更新说明",
        "assets": [
            {
                "name": "StarRailToolbox-0.3.0-release.zip",
                "browser_download_url": "https://example.com/release.zip",
                "size": 10_000_000,
            },
            {
                "name": "StarRailToolbox-0.3.0-app-patch.zip",
                "browser_download_url": "https://example.com/patch.zip",
                "size": 140_000,
            },
            {
                "name": "StarRailToolbox-0.3.0-app-patch.zip.sha256",
                "browser_download_url": "https://example.com/patch.zip.sha256",
                "size": 100,
            },
        ],
    }

    monkeypatch.setattr("core.selfupdate.fetch_latest_release", lambda repo, timeout=10: fake_release)

    info = check_self_update(str(app_dir))
    assert info["ok"] is True
    assert info["currentVersion"] == "0.2.0"
    assert info["latestVersion"] == "0.3.0"
    assert info["hasUpdate"] is True
    assert info["hasPatch"] is True
    assert info["patchName"] == "StarRailToolbox-0.3.0-app-patch.zip"
    assert info["devMode"] is False
