"""Readable Markdown summary of what an ingest run changed (used as the PR body)."""
from __future__ import annotations


def _mb(n: int | None) -> str:
    return "–" if n is None else f"{n / 1e6:.1f} MB"


def _default_size(version: dict) -> int | None:
    arts = {a["abi"]: a["bytes"] for a in version.get("artifacts", [])}
    return arts.get("arm64-v8a") or arts.get("universal") or (next(iter(arts.values())) if arts else None)


def summarize(before: dict, after: dict, failures: list[tuple[str, str]]) -> str:
    lines: list[str] = []
    titles: list[str] = []
    for slug in sorted(after):
        new = after[slug]
        old = before.get(slug)
        nv = new["versions"][0] if new.get("versions") else None
        ov = old["versions"][0] if old and old.get("versions") else None
        if nv is None or (ov and ov["versionCode"] == nv["versionCode"] and ov.get("tag") == nv.get("tag")
                          and [a["sha256"] for a in ov["artifacts"]] == [a["sha256"] for a in nv["artifacts"]]):
            continue
        titles.append(f"{slug} {nv['version']}")
        lines.append(f"### {slug} {ov['version'] + ' → ' if ov else ''}{nv['version']} (build {nv['versionCode']})")
        if nv.get("release_url"):
            lines.append(f"Release: {nv['release_url']}")
        if ov:
            added = sorted(set(nv["permissions"]) - set(ov["permissions"]))
            removed = sorted(set(ov["permissions"]) - set(nv["permissions"]))
            if added:
                lines.append("- **New permissions:** " + ", ".join(f"`{p.rsplit('.', 1)[-1]}`" for p in added))
            if removed:
                lines.append("- Dropped permissions: " + ", ".join(f"`{p.rsplit('.', 1)[-1]}`" for p in removed))
            os_ = [s["sha256"] for s in ov["signers"]]
            ns_ = [s["sha256"] for s in nv["signers"]]
            if os_ != ns_:
                lines.append(f"- **Signer changed:** `{os_[0][:16]}…` → `{ns_[0][:16]}…`")
            if ov.get("internet") != nv.get("internet"):
                lines.append(f"- **Internet:** {'requested' if nv['internet'] else 'no longer requested'}")
            lines.append(f"- Download size: {_mb(_default_size(ov))} → {_mb(_default_size(nv))}")
        else:
            lines.append(f"- First version recorded. Signer `{nv['signers'][0]['sha256'][:16]}…`, {len(nv['permissions'])} permissions.")
        lines.append("")
    if failures:
        lines.append("### Gate failures")
        for slug, msg in failures:
            lines.append(f"- **{slug}**: {msg}")
        lines.append("")
    head = "Ingest: " + (", ".join(titles) if titles else "no new versions")
    return head + "\n\n" + ("\n".join(lines) if lines else "No upstream changes.\n")
