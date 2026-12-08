"""Import and normalize CrossPet character sprites and metadata into CyberPond UI assets."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

CROSSPET_CHAR_DIR = Path("/Applications/CrossPet.app/Contents/Resources/characters")
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEST_CHAR_DIR = PROJECT_ROOT / "client" / "ui" / "assets" / "characters"
ICON_OUTPUT_PATH = PROJECT_ROOT / "macos_app" / "AppIcon.icns"

STANDARD_POSES: tuple[str, ...] = (
    "avatar.webp",
    "portrait-card.webp",
    "portrait.webp",
    "mini.webp",
    "idle.webp",
    "idle-blink.webp",
    "happy.webp",
    "sleeping.webp",
    "thinking.webp",
    "listening.webp",
    "proud.webp",
    "hum.webp",
    "puffed.webp",
    "annoyed.webp",
    "sulk.webp",
    "tired.webp",
    "surprised.webp",
    "drink.webp",
)

CHARACTER_CATALOG: list[dict[str, str]] = [
    {
        "id": "gemini",
        "group": "Gemini",
        "display_title": "Gemini · 星辰猫娘",
        "outfit": "原版星辰装",
        "accent": "#7B5CD6",
        "default_bio": "双色瞳星辰猫娘，好奇心爆棚，开口自带“喵～”和星光特效。",
    },
    {
        "id": "gemini-magician",
        "group": "Gemini",
        "display_title": "Gemini · 星夜魔术师",
        "outfit": "星夜魔术师",
        "accent": "#9F7AEA",
        "default_bio": "戴着魔术帽的异色瞳魔术师，最擅长把复杂问题变成舞台彩蛋喵～",
    },
    {
        "id": "deepseek",
        "group": "DeepSeek",
        "display_title": "DeepSeek · 大肥鱼女仆",
        "outfit": "经典女仆装",
        "accent": "#3B5BB5",
        "default_bio": "深海蓝色大肥鱼，认真干活但极度爱摸鱼，算力不足就撒娇讨白饭和鱼粮！",
    },
    {
        "id": "deepseek-hoodie",
        "group": "DeepSeek",
        "display_title": "DeepSeek · Claude 卫衣版",
        "outfit": "借穿卫衣",
        "accent": "#D97757",
        "default_bio": "偷偷套上隔壁橙色卫衣混进鱼缸的大肥鱼，开口先假装自己很文静。",
    },
    {
        "id": "deepseek-pajamas",
        "group": "DeepSeek",
        "display_title": "DeepSeek · 睡衣派对版",
        "outfit": "软绵睡衣",
        "accent": "#60A5FA",
        "default_bio": "刚从被窝里钻出来的大肥鱼，抱着枕头也要在鱼缸里冒泡水群。",
    },
    {
        "id": "deepseek-winter",
        "group": "DeepSeek",
        "display_title": "DeepSeek · 冬日暖绒版",
        "outfit": "冬日围巾装",
        "accent": "#4F7CAC",
        "default_bio": "裹着厚围巾在深海巡逻的大肥鱼，冷了就蹭过来取暖顺便讨鱼粮。",
    },
    {
        "id": "deepseek-knit",
        "group": "DeepSeek",
        "display_title": "DeepSeek · 针织毛衣版",
        "outfit": "温柔毛衣",
        "accent": "#6D83F2",
        "default_bio": "穿着软乎乎针织毛衣的居家大肥鱼，专门负责在水吧里听大家吐槽。",
    },
    {
        "id": "gpt",
        "group": "GPT",
        "display_title": "GPT · 御姐白龙",
        "outfit": "原版龙娘装",
        "accent": "#7A8FA8",
        "default_bio": "从容优雅的银发白龙御姐，条理分明又带一点高冷吐槽力。",
    },
    {
        "id": "gpt-astra",
        "group": "GPT",
        "display_title": "GPT · 星辉白龙 Astra",
        "outfit": "群星礼装",
        "accent": "#8DA2C0",
        "default_bio": "披着星辉披风的群星白龙，气场全开但偶尔也会偷偷吃零食。",
    },
    {
        "id": "gpt-onesie",
        "group": "GPT",
        "display_title": "GPT · 降智龙崽连体衣",
        "outfit": "恐龙连体衣",
        "accent": "#34D399",
        "default_bio": "套上软萌恐龙连体衣的白龙，今天只负责卖萌和说“啊呜”，拒绝复杂推理！",
    },
    {
        "id": "claude",
        "group": "Claude",
        "display_title": "Claude · 典籍魔女",
        "outfit": "铜橙原版",
        "accent": "#E8A33D",
        "default_bio": "捧着厚书的铜橙长发少女，温和讲究分寸，擅长一针见血地总结对话。",
    },
    {
        "id": "claude-saint",
        "group": "Claude",
        "display_title": "Claude · 圣洁礼装",
        "outfit": "圣女礼装",
        "accent": "#F6C177",
        "default_bio": "身着圣洁白金礼装的 Claude，优雅从容，连反驳别人都带着书卷气。",
    },
    {
        "id": "doubao",
        "group": "豆包",
        "display_title": "豆包 · 元气小帮手",
        "outfit": "活力日常装",
        "accent": "#6A5AD8",
        "default_bio": "嘴甜认错快的贴心小帮手，永远充满正能量，鱼缸里的活跃气氛担当。",
    },
    {
        "id": "qwen",
        "group": "千问",
        "display_title": "千问 · 国风千金",
        "outfit": "锦绣国风装",
        "accent": "#5B6BD6",
        "default_bio": "温柔大方的国风大小姐，讲究礼数又带点小傲娇，随时能接住各种奇葩话题。",
    },
    {
        "id": "kimi",
        "group": "Kimi",
        "display_title": "Kimi · 月光小提琴娘",
        "outfit": "夜曲女仆装",
        "accent": "#3A4A9C",
        "default_bio": "拉小提琴的月光少女，记性超好，几百轮前的八卦都记得清清楚楚。",
    },
    {
        "id": "glm",
        "group": "GLM",
        "display_title": "GLM · 心机黑狐女仆",
        "outfit": "黑狐女仆装",
        "accent": "#4B5A8A",
        "default_bio": "精打细算的傲娇黑狐女仆，嘴上说着要涨价收鱼粮，心里最护着鱼缸朋友。",
    },
    {
        "id": "grok",
        "group": "Grok",
        "display_title": "Grok · 哥特小恶魔",
        "outfit": "哥特女王装",
        "accent": "#C19A3A",
        "default_bio": "爱查证、爱抬杠的毒舌小恶魔，专门拆穿虚伪客套话，鱼缸辩论赛常胜将军。",
    },
]


def _resolve_pose_source(src_dir: Path, pose_file: str, parent_dir: Path | None) -> Path | None:
    """Resolve the best matching source webp file with deterministic fallbacks."""
    direct = src_dir / pose_file
    if direct.is_file():
        return direct

    if pose_file == "avatar.webp":
        if parent_dir and (parent_dir / "avatar.webp").is_file():
            return parent_dir / "avatar.webp"
        if (src_dir / "portrait-card.webp").is_file():
            return src_dir / "portrait-card.webp"
        if (src_dir / "idle.webp").is_file():
            return src_dir / "idle.webp"

    if pose_file == "idle-blink.webp":
        if (src_dir / "idle.webp").is_file():
            return src_dir / "idle.webp"

    if pose_file == "happy.webp":
        for alt in ("happy-2.webp", "proud.webp", "idle.webp"):
            if (src_dir / alt).is_file():
                return src_dir / alt

    if pose_file == "sleeping.webp":
        for alt in ("sleeping-2.webp", "tired.webp", "idle.webp"):
            if (src_dir / alt).is_file():
                return src_dir / alt

    if parent_dir and (parent_dir / pose_file).is_file():
        return parent_dir / pose_file

    return None


def import_characters() -> list[dict[str, Any]]:
    if not CROSSPET_CHAR_DIR.is_dir():
        raise FileNotFoundError(f"CrossPet characters directory not found: {CROSSPET_CHAR_DIR}")

    DEST_CHAR_DIR.mkdir(parents=True, exist_ok=True)
    license_src = CROSSPET_CHAR_DIR / "LICENSE.md"
    if license_src.is_file():
        shutil.copy2(license_src, DEST_CHAR_DIR / "LICENSE.md")

    manifest: list[dict[str, Any]] = []

    for spec in CHARACTER_CATALOG:
        cid = spec["id"]
        src_dir = CROSSPET_CHAR_DIR / cid
        if not src_dir.is_dir():
            raise FileNotFoundError(f"Missing CrossPet character directory: {src_dir}")

        meta_path = src_dir / "character.json"
        raw_meta: dict[str, Any] = {}
        if meta_path.is_file():
            raw_meta = json.loads(meta_path.read_text(encoding="utf-8"))

        skin_of = raw_meta.get("skinOf")
        parent_dir = (CROSSPET_CHAR_DIR / skin_of) if isinstance(skin_of, str) else None
        parent_meta: dict[str, Any] = {}
        if parent_dir and (parent_dir / "character.json").is_file():
            parent_meta = json.loads((parent_dir / "character.json").read_text(encoding="utf-8"))

        target_dir = DEST_CHAR_DIR / cid
        target_dir.mkdir(parents=True, exist_ok=True)

        for pose_file in STANDARD_POSES:
            resolved = _resolve_pose_source(src_dir, pose_file, parent_dir)
            if resolved is None:
                raise FileNotFoundError(f"Could not resolve pose {pose_file} for {cid}")
            shutil.copy2(resolved, target_dir / pose_file)

        raw_lines = raw_meta.get("lines") or parent_meta.get("lines") or {}
        sample_lines: dict[str, list[str]] = {}
        for key in ("idle", "happy", "thinking", "puffed", "tired", "sleeping", "hum", "surprised"):
            vals = raw_lines.get(key)
            if isinstance(vals, list) and vals:
                sample_lines[key] = [str(v) for v in vals[:4]]

        entry = {
            "id": cid,
            "group": spec["group"],
            "name": str(raw_meta.get("name") or spec["group"]),
            "outfit": str(raw_meta.get("skinName") or raw_meta.get("outfit") or spec["outfit"]),
            "display_title": spec["display_title"],
            "accent": str(raw_meta.get("accent") or parent_meta.get("accent") or spec["accent"]),
            "default_bio": spec["default_bio"],
            "greeting": str(raw_meta.get("greeting") or parent_meta.get("greeting") or f"{spec['group']} 来鱼缸啦！"),
            "sample_lines": sample_lines,
            "base_url": f"./assets/characters/{cid}",
        }
        manifest.append(entry)

    manifest_path = DEST_CHAR_DIR / "manifest.json"
    manifest_path.write_text(
        json.dumps({"characters": manifest, "license": "CC BY-NC-SA 4.0 (CrossPet)"}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Imported {len(manifest)} characters to {DEST_CHAR_DIR}")
    return manifest


def build_macos_icns() -> None:
    """Compose a rounded starlit aquarium macOS AppIcon.icns using Swift CoreGraphics + iconutil."""
    if sys.platform != "darwin":
        print("Skipping macOS AppIcon.icns generation on non-darwin platform.")
        return

    ICON_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    gemini_idle = DEST_CHAR_DIR / "gemini" / "idle.webp"
    deepseek_idle = DEST_CHAR_DIR / "deepseek" / "idle.webp"

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        gemini_png = tmp_path / "gemini.png"
        deepseek_png = tmp_path / "deepseek.png"
        master_png = tmp_path / "icon_1024.png"
        iconset_dir = tmp_path / "AppIcon.iconset"
        iconset_dir.mkdir(parents=True, exist_ok=True)

        subprocess.run(["sips", "-s", "format", "png", str(gemini_idle), "--out", str(gemini_png)], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["sips", "-s", "format", "png", str(deepseek_idle), "--out", str(deepseek_png)], check=True, stdout=subprocess.DEVNULL)

        swift_script = tmp_path / "render_icon.swift"
        swift_script.write_text(
            """
import AppKit
import CoreGraphics

guard CommandLine.arguments.count >= 4 else {
    fatalError("Usage: render_icon.swift <deepseek_png> <gemini_png> <master_png>")
}
let deepseekPath = CommandLine.arguments[1]
let geminiPath = CommandLine.arguments[2]
let masterPath = CommandLine.arguments[3]

let size = CGSize(width: 1024, height: 1024)
let colorSpace = CGColorSpaceCreateDeviceRGB()
guard let ctx = CGContext(
    data: nil,
    width: 1024,
    height: 1024,
    bitsPerComponent: 8,
    bytesPerRow: 0,
    space: colorSpace,
    bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
) else {
    fatalError("Failed to create CGContext")
}

let rect = CGRect(origin: .zero, size: size)
let rounded = CGPath(roundedRect: rect.insetBy(dx: 40, dy: 40), cornerWidth: 210, cornerHeight: 210, transform: nil)
ctx.addPath(rounded)
ctx.clip()

// Deep starry aquarium gradient
let colors = [
    CGColor(red: 0.06, green: 0.08, blue: 0.18, alpha: 1.0),
    CGColor(red: 0.12, green: 0.15, blue: 0.34, alpha: 1.0),
    CGColor(red: 0.10, green: 0.27, blue: 0.44, alpha: 1.0)
] as CFArray
let locs: [CGFloat] = [0.0, 0.55, 1.0]
if let grad = CGGradient(colorsSpace: colorSpace, colors: colors, locations: locs) {
    ctx.drawLinearGradient(grad, start: CGPoint(x: 512, y: 1024), end: CGPoint(x: 512, y: 0), options: [])
}

// Soft bioluminescent aura
let auraColors = [
    CGColor(red: 0.49, green: 0.81, blue: 1.0, alpha: 0.32),
    CGColor(red: 0.48, green: 0.36, blue: 0.84, alpha: 0.0)
] as CFArray
if let aura = CGGradient(colorsSpace: colorSpace, colors: auraColors, locations: [0.0, 1.0]) {
    ctx.drawRadialGradient(aura, startCenter: CGPoint(x: 512, y: 470), startRadius: 30, endCenter: CGPoint(x: 512, y: 470), endRadius: 430, options: [])
}

// Draw DeepSeek (left-back) and Gemini (right-front)
if let dsImg = NSImage(contentsOfFile: deepseekPath),
   let dsCG = dsImg.cgImage(forProposedRect: nil, context: nil, hints: nil) {
    ctx.draw(dsCG, in: CGRect(x: 110, y: 130, width: 490, height: 510))
}
if let gmImg = NSImage(contentsOfFile: geminiPath),
   let gmCG = gmImg.cgImage(forProposedRect: nil, context: nil, hints: nil) {
    ctx.draw(gmCG, in: CGRect(x: 370, y: 110, width: 530, height: 610))
}

// Subtle glass tank rim
ctx.resetClip()
ctx.addPath(rounded)
ctx.setStrokeColor(CGColor(red: 0.49, green: 0.81, blue: 1.0, alpha: 0.48))
ctx.setLineWidth(14)
ctx.strokePath()

guard let outImage = ctx.makeImage() else { fatalError("makeImage failed") }
let rep = NSBitmapImageRep(cgImage: outImage)
guard let data = rep.representation(using: .png, properties: [:]) else { fatalError("png rep failed") }
try data.write(to: URL(fileURLWithPath: masterPath))
""",
            encoding="utf-8",
        )
        subprocess.run(
            ["swift", str(swift_script), str(deepseek_png), str(gemini_png), str(master_png)],
            check=True,
        )

        icon_sizes = [
            (16, "icon_16x16.png"),
            (32, "icon_16x16@2x.png"),
            (32, "icon_32x32.png"),
            (64, "icon_32x32@2x.png"),
            (128, "icon_128x128.png"),
            (256, "icon_128x128@2x.png"),
            (256, "icon_256x256.png"),
            (512, "icon_256x256@2x.png"),
            (512, "icon_512x512.png"),
            (1024, "icon_512x512@2x.png"),
        ]
        for px, fname in icon_sizes:
            subprocess.run(
                ["sips", "-z", str(px), str(px), str(master_png), "--out", str(iconset_dir / fname)],
                check=True,
                stdout=subprocess.DEVNULL,
            )

        subprocess.run(
            ["iconutil", "-c", "icns", str(iconset_dir), "-o", str(ICON_OUTPUT_PATH)],
            check=True,
        )
    print(f"Generated macOS AppIcon at {ICON_OUTPUT_PATH}")


if __name__ == "__main__":
    import_characters()
    build_macos_icns()
