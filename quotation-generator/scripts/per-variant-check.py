#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""同编码多规格报价单：逐行核对 + 生成可 build 的 quotation_build.json。

背景：check_service_content.py 用 {服务编码: 记录} 建索引，同 code 的第二个 aiCode 会覆盖
第一个；一张单里两行同 code（工作签「新办理 / 身份转让」、签证延期「商务签 / 工作签」等）
按整单核对时必报「缺 N 条 / 多 N 条」，而 --skip-content-check 在业务目录一律被拒。

做法（对应 references/content-check.md「同一单里必须保留两行同 code 时」）：
  1. 每行按 ai_code（缺失时按 code + 办理时间）定位到本次 fetch 的原始记录；
  2. 生成 q_rowNN.json（只含该记录）与 check_rowNN.json（只含该行、query_result_file 指向它），
     逐行跑 check_service_content.py，全部必须通过；
  3. 全部通过后写 quotation_build.json：删 `_meta.query_result_file`、各行 `ai_code` 置 null；
     用它 build，用原始 quotation.json 跑 verify（编码与金额都还在成稿里）。

用法：
    python3 scripts/per-variant-check.py --workdir <WORKDIR>
    python3 scripts/build_quotation.py --entity xian --data <WORKDIR>/quotation_build.json --output ...
    python3 scripts/verify_quotation.py --entity xian --input ... --data <WORKDIR>/quotation.json
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from scripts.query_source import checked_path, read_query
from scripts.check_service_content import parse as parse_content  # noqa: E402


def norm(s):
    return (s or '').replace(' ', '')


def find_record(row, records):
    ai = row.get('ai_code')
    if ai:
        for r in records:
            if r.get('查询aiCode') == ai:
                return r
    cands = [r for r in records if str(r.get('服务编码')) == str(row.get('code'))]
    if len(cands) > 1:
        want = norm(row.get('days'))
        cands = [r for r in cands
                 if norm(parse_content(r['服务内容'])['days']).startswith(norm(want)[:4])] or cands
    if len(cands) != 1:
        raise SystemExit(f'❌ 无法唯一确定 {row.get("code")} 的接口记录（候选 {len(cands)} 条）：{row.get("name")}')
    return cands[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workdir', required=True)
    ap.add_argument('--build-name', default='quotation_build.json')
    a = ap.parse_args()

    w = os.path.abspath(a.workdir)
    main_file = checked_path(os.path.join(w, 'quotation.json'))
    with main_file.open(encoding='utf-8') as f:
        data = json.load(f)
    query, stamp = read_query('queried_services.json', main_file, fresh=True)
    records = query['services']
    checker = os.path.join(HERE, 'check_service_content.py')

    failed = []
    for i, row in enumerate(data['services'], 1):
        rec = find_record(row, records)
        qf, cf = f'q_row{i:02d}.json', f'check_row{i:02d}.json'
        with checked_path(os.path.join(w, qf)).open('w', encoding='utf-8') as out:
            json.dump(dict(query, services=[rec]), out, ensure_ascii=False, indent=2)
        os.utime(os.path.join(w, qf), (stamp, stamp))
        one = json.loads(json.dumps(data))
        one['services'] = [row]
        one.setdefault('_meta', {})['query_result_file'] = qf
        json.dump(one, open(os.path.join(w, cf), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        r = subprocess.run([sys.executable, checker, '--data', os.path.join(w, cf)],
                           capture_output=True, text=True)
        ok = r.returncode == 0
        print(('✅' if ok else '❌'), f'行{i} {row.get("code")} {row.get("name")}')
        if not ok:
            failed.append(i)
            print((r.stdout + r.stderr).strip()[-1200:])

    if failed:
        print(f'\n❌ {len(failed)} 行未通过核对，未生成 {a.build_name}：{failed}')
        return 1

    build = json.loads(json.dumps(data))
    build.get('_meta', {}).pop('query_result_file', None)
    for s in build['services']:
        s['ai_code'] = None
    json.dump(build, open(os.path.join(w, a.build_name), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)
    print(f'\n✅ 全部 {len(data["services"])} 行核对通过，已生成 {a.build_name}'
          '（build 用它，verify 仍用 quotation.json）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
