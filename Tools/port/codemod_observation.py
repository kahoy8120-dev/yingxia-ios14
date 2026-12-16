#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 Observation（iOS 17）写法机械迁移到 ObservableObject（iOS 13+）。
只做"能编译"这一层，不做语义修正——@Published 的关键属性要人工补（见 移植清单.md 第 3 阶段）。

用法：
  python3 Tools/port/codemod_observation.py <源码根目录> [--dry]
"""
import re, sys, os, json

# ---------- 第一遍：收集 @Observable 类名 ----------
CLASS_LINE = re.compile(r"@Observable\b")
NAME_AFTER_CLASS = re.compile(r"class\s+(\w+)")

ENV_TYPED = re.compile(r"@Environment\(\s*([A-Za-z_][\w.]*)\.self\s*\)\s+(private\s+|fileprivate\s+)?var\s+(\w+)")
BINDABLE = re.compile(r"@Bindable\s+(var\s+\w+)")
STATE_INIT = re.compile(r"@State\s+(private\s+|fileprivate\s+)?var\s+(\w+)\s*(?::\s*[\w<>\[\].]+\s*)?=\s*([A-Za-z_]\w*)\s*\(")

def swift_files(root):
    for d, _, fs in os.walk(root):
        if "/.git" in d or d.endswith("/build"):
            continue
        for f in fs:
            if f.endswith(".swift"):
                yield os.path.join(d, f)

def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    dry = "--dry" in sys.argv

    files = list(swift_files(root))
    observable = set()
    for f in files:
        try:
            for line in open(f, encoding="utf-8", errors="replace"):
                if "@Observable" in line and "class" in line:
                    m = NAME_AFTER_CLASS.search(line)
                    if m:
                        observable.add(m.group(1))
        except OSError:
            pass

    stats = {"files": 0, "observable_decl": 0, "ignored": 0, "bindable": 0,
             "typed_env": 0, "state_object": 0}
    for f in files:
        src = open(f, encoding="utf-8", errors="replace").read()
        orig = src
        out, changed_decl = [], 0
        for line in src.split("\n"):
            if "@Observable" in line:
                if "class" in line:
                    line = line.replace("@Observable ", "").replace("@Observable", "")
                    head, sep, tail = line.partition("{")
                    if sep:
                        if ":" in head.split("class", 1)[-1]:
                            head = head.rstrip() + ", ObservableObject "
                        else:
                            head = head.rstrip() + ": ObservableObject "
                        line = head + sep + tail
                    changed_decl += 1
                else:
                    line = line.replace("@Observable ", "").replace("@Observable", "")
            if "@ObservationIgnored" in line:
                line = line.replace("@ObservationIgnored ", "").replace("@ObservationIgnored", "")
                stats["ignored"] += 1
            line = BINDABLE.sub(r"@ObservedObject \1", line)
            if "@Bindable" in orig:
                stats["bindable"] += 0
            m = ENV_TYPED.search(line)
            if m:
                line = ENV_TYPED.sub(
                    lambda mm: "@EnvironmentObject %svar %s: %s" % (mm.group(2) or "", mm.group(3), mm.group(1)),
                    line)
                stats["typed_env"] += 1
            m2 = STATE_INIT.search(line)
            if m2 and m2.group(3) in observable:
                line = line.replace("@State", "@StateObject", 1)
                stats["state_object"] += 1
            out.append(line)
        src = "\n".join(out)
        if "@Bindable " in orig:
            stats["bindable"] += orig.count("@Bindable ")
        if src != orig:
            stats["files"] += 1
            stats["observable_decl"] += changed_decl
            if not dry:
                open(f, "w", encoding="utf-8").write(src)

    print(json.dumps(stats, ensure_ascii=False, indent=2))
    print("发现的 @Observable 类型 %d 个" % len(observable))

if __name__ == "__main__":
    main()
