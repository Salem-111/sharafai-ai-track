#!/usr/bin/env python3
"""استخراج النطاقات من ملف روابط ضخم وعدّها بمرور واحد.

الاستخدام:
    python domain_counter.py urls.txt -o domains.csv --bad bad_lines.txt
"""
import argparse
import csv
import ipaddress
import re
import sys
import time
from collections import Counter
from functools import lru_cache
from urllib.parse import urlsplit

MAX_LINE = 64 * 1024  # أقصى ما يُقرأ من السطر؛ النطاق يقع دائماً في أوله
STRIP_PREFIX = re.compile(r"^(?:www\d{0,3}|m|mobile)\.")
SCHEME = re.compile(r"^([a-z][a-z0-9+.\-]*)://", re.I)
AUTHORITY_END = re.compile(r"[/?#\\\s]")
LABEL = re.compile(r"(?!-)[a-z0-9_\-]{1,63}(?<!-)\Z")
# أخطاء شائعة: http//x.com أو http:/x.com أو http:\\x.com أو hxxp://x.com
BROKEN_SCHEME = re.compile(r"^(?:h(?:tt|xx)ps?)(?::[/\\]*|[/\\]{2,})", re.I)
WEB_SCHEMES = {"http", "https", "ftp", "ws", "wss"}


def extract_domain(url):
    """تعيد النطاق الموحد، أو None إذا كان الرابط غير صالح."""
    url = url.strip().strip("\"'<>,;")
    if not url:
        return None

    url, fixed = BROKEN_SCHEME.subn("http://", url, count=1)
    match = SCHEME.match(url)
    if match:
        if not fixed and match.group(1).lower() not in WEB_SCHEMES:
            return None
        rest = url[match.end():]
    elif url.startswith("//"):
        rest = url[2:]
    else:
        rest = url  # رابط بلا بروتوكول

    # نمرر لـ urlsplit جزء المضيف فقط، فلا نحلل المسارات الطويلة
    authority = AUTHORITY_END.split(rest, maxsplit=1)[0]
    if len(authority) > 1024:  # يحمي ذاكرة التخزين المؤقت من القيم الشاذة
        return None
    return normalize_authority(authority, bool(match))


@lru_cache(maxsize=100_000)
def normalize_authority(authority, has_scheme):
    """توحيد جزء المضيف؛ النتيجة تُحفظ لأن المضيفين يتكررون كثيراً."""
    try:
        parts = urlsplit("//" + authority)
        host = parts.hostname  # يحذف المنفذ وبيانات الدخول ويحول لأحرف صغيرة
        parts.port             # يرفع ValueError إذا كان المنفذ غير صالح
    except ValueError:
        return None
    if not host:
        return None

    # بلا بروتوكول: mailto:a@b.com ليس رابط ويب
    if not has_scheme and parts.username is not None:
        return None

    host = host.rstrip(".")
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        pass

    # توحيد النطاقات الدولية (العربية مثلاً) مع صيغتها xn--
    if not host.isascii():
        try:
            host = host.encode("idna").decode("ascii")
        except UnicodeError:
            return None

    # حذف البادئات المتكررة، دون ترك لاحقة وحدها (m.com تبقى كما هي)
    while True:
        prefix = STRIP_PREFIX.match(host)
        if not prefix or "." not in host[prefix.end():]:
            break
        host = host[prefix.end():]

    labels = host.split(".")
    if len(host) > 253 or len(labels) < 2 or labels[-1].isdigit():
        return None
    if not all(LABEL.match(label) for label in labels):
        return None
    return host


def read_lines(stream):
    """مولّد أسطر بذاكرة محدودة حتى لو كان الملف بلا فواصل أسطر."""
    while True:
        line = stream.readline(MAX_LINE)
        if not line:
            return
        tail = line
        while len(tail) == MAX_LINE and not tail.endswith(b"\n"):
            tail = stream.readline(MAX_LINE)  # تجاهل بقية السطر الطويل
        yield line


def count_domains(path, bad_path=None):
    counts = Counter()
    total = bad = 0
    bad_file = open(bad_path, "wb") if bad_path else None
    try:
        with open(path, "rb", buffering=8 * 1024 * 1024) as stream:
            for raw in read_lines(stream):
                line = raw.decode("utf-8", errors="replace").lstrip("\ufeff").strip()
                if not line or line.startswith("#"):
                    continue
                total += 1
                domain = extract_domain(line)
                if domain:
                    counts[domain] += 1
                else:
                    bad += 1
                    if bad_file:
                        bad_file.write(raw.rstrip(b"\r\n") + b"\n")
                if total % 1_000_000 == 0:
                    print(f"... {total:,} lines", file=sys.stderr)
    finally:
        if bad_file:
            bad_file.close()
    return counts, total, bad


def main():
    parser = argparse.ArgumentParser(description="Count unique domains in a URL file")
    parser.add_argument("input")
    parser.add_argument("-o", "--output", default="domains.csv")
    parser.add_argument("--bad", help="file to store rejected lines")
    args = parser.parse_args()

    start = time.perf_counter()
    counts, total, bad = count_domains(args.input, args.bad)

    with open(args.output, "w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out)
        writer.writerow(["domain", "count"])
        writer.writerows(counts.most_common())

    print(f"URLs: {total:,} | rejected: {bad:,} | unique domains: {len(counts):,} "
          f"| time: {time.perf_counter() - start:.1f}s")
    for domain, count in counts.most_common(20):
        print(f"{count:>12,}  {domain}")


if __name__ == "__main__":
    main()
