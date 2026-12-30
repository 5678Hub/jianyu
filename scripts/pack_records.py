#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
清洗 data/records.slim.json 中的串列/污染项目名，并打包为字典压缩格式 data/records.pack.json。
用法：python scripts/pack_records.py
"""
import gzip
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IN_PATH = ROOT / "data" / "records.slim.json"
OUT_PATH = ROOT / "data" / "records.pack.json"

MICROBES = "菌落总数|大肠菌群|大肠埃希氏菌|霉菌|乳酸菌数|沙门氏菌|金黄色葡萄球菌|蜡样芽胞杆菌"


def dict_add(arr: list, idx_map: dict, val: str) -> int:
    if not val:
        return -1
    idx = idx_map.get(val)
    if idx is None:
        idx = len(arr)
        arr.append(val)
        idx_map[val] = idx
    return idx


def fix_item_name(s: str) -> str:
    s = (s or "").strip()
    if not s:
        return ""
    s = re.sub(r"大肠[0-9⁰¹²³⁴⁵⁶⁷⁸⁹]*埃希[0-9⁰¹²³⁴⁵⁶⁷⁸⁹]*氏[0-9⁰¹²³⁴⁵⁶⁷⁸⁹]*菌", "大肠埃希氏菌", s)
    s = re.sub(rf"^[0-9⁰¹²³⁴⁵⁶⁷⁸⁹]+(?=({MICROBES}))", "", s)
    for old, new in [
        ("以A1计", "以Al计"), ("以Ah计", "以Al计"), ("以Ali计", "以Al计"),
        ("辆(以Cdi计", "镉（以Cd计）"), ("辆（以Cdi计", "镉（以Cd计）"),
        ("(KOII)", "(KOH)"), ("（KOII）", "（KOH）"),
        ("以₂₃NaCO计", "以Na2CO3计"), ("总碱量₂₃(以NaCO计)", "总碱量（以Na2CO3计）"),
        ("阴离子合成洗涤剂以十二烷基苯磺酸钠计", "阴离子合成洗涤剂（以十二烷基苯磺酸钠计）"),
        ("噻虫嗪扑", "噻虫嗪"),
    ]:
        s = s.replace(old, new)
    s = re.sub(r"防腐剂混合使用时各自用量占其最大使用量的比例之$", "防腐剂混合使用时各自用量占其最大使用量的比例之和", s)
    s = s.strip(" ,，;；.。|lIⅡ、")
    if s.count("(") + s.count("（") > s.count(")") + s.count("）"):
        s += "）"
    return s


def is_phantom(s: str) -> bool:
    if not s:
        return True
    if re.match(r"^可[0-9]*接受", s) and not re.search(r"[,，]\s*[\u4e00-\u9fa5]", s):
        return True
    if re.match(r"^[0-9]*(c\s*=|m\s*=|M\s*=|n\s*=)", s):
        return True
    if re.match(r"^[lIⅡ\s]*[<>≤≥＜＞]?\s*\d+(\.\d+)?\s*(CFU|mg|μg|ug|g|%|mL|kg|/)", s, re.I):
        return True
    return False


def clean_items(raw_items: list) -> list:
    out = []
    for fi in (raw_items or []):
        it = (fi.get("item") or "").strip()
        res = (fi.get("result") or "").strip()
        lim = (fi.get("limit") or "").strip()
        if not it:
            continue
        m_gd = re.match(r"^(可[0-9]*接受[^,，]+)[,，]\s*(.+)$", it)
        if m_gd:
            if out and not out[-1][2]:
                out[-1][2] = m_gd.group(1).strip()
            it = fix_item_name(m_gd.group(2))
        if is_phantom(it):
            if out and (not out[-1][2] or out[-1][2].startswith("满")):
                out[-1][2] = it if not out[-1][2] else f"{out[-1][2]}；{it}"
            continue
        m_emb = re.match(r"^(脱氢乙酸及其钠盐[（(]以脱氢乙酸)(\d+\.\d+\s*g/kg)(计[）)])$", it)
        if m_emb:
            it = m_emb.group(1) + m_emb.group(3)
            res = res or m_emb.group(2)
        m_pre1 = re.match(r"^(?:不得检出|不得使用)[;；,，\s]+(.+)$", it)
        if m_pre1:
            it = m_pre1.group(1).strip()
        m_pre2 = re.match(r"^(?:[<>≤≥]?\s*\d+(?:\.\d+)?\s*(?:mg/kg|g/kg|gkg|mgkg|μg/kg)[.\s]*)+([\u4e00-\u9fa5].+)$", it, re.I)
        if m_pre2:
            val = re.search(r"[<>≤≥]?\s*\d+(?:\.\d+)?\s*(?:mg/kg|g/kg|gkg|mgkg|μg/kg)", it, re.I).group(0)
            it = m_pre2.group(1).strip()
            if not res and not val.startswith("≤"):
                res = val
        if it.startswith("大肠菌群检出不得检出；"):
            out.append(["大肠菌群", "检出", "不得检出"])
            it = fix_item_name(it[len("大肠菌群检出不得检出；"):])
        m_known = re.match(r"^(菌落总数|大肠菌群|大肠埃希氏菌|霉菌和酵母|霉菌|过氧化值[（(]以脂肪计[）)])\s*[ⅡlI]?\s*([\d<].+)$", it)
        if m_known:
            it = fix_item_name(m_known.group(1))
            rest = m_known.group(2).strip()
            m_sep = re.match(r"^(.+?)(?:[lI|]{1,2})(≤.+|n\s*[=-].+)$", rest)
            r_val, l_val = (m_sep.group(1).strip(), m_sep.group(2).strip()) if m_sep else (rest, "")
            if not res:
                res = r_val
            elif res.startswith(("≤", "n", "ln")):
                lim = lim or res.lstrip("lI")
                res = r_val
            lim = lim or l_val
        else:
            m_ocr = re.match(
                r"^([\u4e00-\u9fa5A-Za-z0-9()（）,\s，\-\[\]·]+?)\s*[ⅡlI]?\s*(\d+(?:\.\d+)?(?:×10[⁰¹²³⁴⁵⁶⁷⁸⁹°'*0-9]*)?\s*(?:mg/?kg|mgkg|g/?100g|g100g|g/?kg|gkg|mg/?g|μg/?kg|Hg/?kg|CFU/?g|CFU/?mL|CFUg)[^≤n]*)(.*)$",
                it, re.I,
            )
            if m_ocr and re.search(r"[\u4e00-\u9fa5]", m_ocr.group(1)):
                left = fix_item_name(m_ocr.group(1))
                mid = m_ocr.group(2).strip(" lIⅡ|.").replace("Hg/kg", "μg/kg")
                tail = m_ocr.group(3).strip(" lIⅡ|.")
                if len(left) >= 2:
                    it = left
                    if not res:
                        res = mid
                    elif res.startswith(("≤", "n=", "n-", "ln")):
                        lim = lim or res.lstrip("lI")
                        res = mid
                    lim = lim or tail
        if "；" in it:
            parts = [fix_item_name(p) for p in it.split("；") if fix_item_name(p)]
            if len(parts) > 1:
                r_parts = res.split("；") if "；" in res else None
                l_parts = lim.split("；") if "；" in lim else None
                for i, p in enumerate(parts):
                    out.append([p, r_parts[i].strip() if r_parts and i < len(r_parts) else (res if i == 0 else ""), l_parts[i].strip() if l_parts and i < len(l_parts) else (lim if i == 0 else "")])
                continue
        clean = fix_item_name(it)
        if clean and not is_phantom(clean):
            out.append([clean, res, lim])
    return out


def pack(in_path: Path = IN_PATH, out_path: Path = OUT_PATH) -> None:
    data = json.loads(in_path.read_text(encoding="utf-8"))
    meta = data.get("_meta", {})
    recs = data.get("records", [])

    cols = ("src", "lvl", "prv", "bno", "bdt", "url", "big", "sub", "inst", "itm", "lim")
    dicts = {c: [] for c in cols}
    maps = {c: {} for c in cols}

    rows = []
    for r in recs:
        f_raw = r.get("food_name_raw") or ""
        f_can = r.get("food_name_canonical") or ""
        if f_can == f_raw:
            f_can = ""
        items = [
            [dict_add(dicts["itm"], maps["itm"], it), res, dict_add(dicts["lim"], maps["lim"], lim)]
            for it, res, lim in clean_items(r.get("failed_items") or [])
        ]
        rows.append([
            r.get("id") or "",
            dict_add(dicts["src"], maps["src"], r.get("source") or ""),
            dict_add(dicts["lvl"], maps["lvl"], r.get("level") or ""),
            dict_add(dicts["prv"], maps["prv"], r.get("province") or ""),
            dict_add(dicts["bno"], maps["bno"], r.get("bulletin_no") or ""),
            dict_add(dicts["bdt"], maps["bdt"], r.get("bulletin_date") or ""),
            dict_add(dicts["url"], maps["url"], r.get("bulletin_url") or ""),
            f_raw, f_can,
            dict_add(dicts["big"], maps["big"], r.get("big_category") or ""),
            dict_add(dicts["sub"], maps["sub"], r.get("sub_category") or ""),
            r.get("prod_name") or "", r.get("prod_addr") or "",
            r.get("sampler_name") or "", r.get("sampler_addr") or "",
            r.get("brand") or "", r.get("spec") or "", r.get("prod_date") or "",
            r.get("sampling_no") or "",
            dict_add(dicts["inst"], maps["inst"], r.get("inst") or ""),
            r.get("note") or "", 1 if r.get("ocr") else 0, items,
        ])

    packed = {"_pack": 1, "_meta": meta, "d": dicts, "r": rows}
    out_bytes = json.dumps(packed, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    out_path.write_bytes(out_bytes)
    in_bytes = in_path.read_bytes()
    print(f"[OK] {len(recs)} records | unique items={len(dicts['itm'])} | {len(in_bytes)/1048576:.2f} MB -> {len(out_bytes)/1048576:.2f} MB | gz {len(gzip.compress(out_bytes, 9))/1024:.1f} KB")


if __name__ == "__main__":
    pack()
