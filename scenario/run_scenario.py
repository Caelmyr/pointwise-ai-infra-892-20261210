#!/usr/bin/env python3
"""End-to-end court-sand scenario driver (standard library only).

Runs the real HTTP service for the S10 delivery and the CLI entry point for the
parallel S12 diversion book, then restarts the service and replays the original
requests to prove idempotency and single-receipt semantics.
"""
import http.client
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAYLOAD = ROOT / 'scenario' / 'payloads'
STATE = ROOT / 'var'
STATE.mkdir(exist_ok=True)
ENV = {**os.environ, 'PYTHONPATH': str(ROOT / 'src')}
YARD = 'grass-yard'
STEP = 0


def load(name):
    return json.loads((PAYLOAD / name).read_text(encoding='utf-8'))


def heading(text):
    print('\n' + '=' * 78 + f'\n{text}\n' + '=' * 78)


def show(title, value):
    print(f'\n--- {title} ---')
    print(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True))


def http_call(host, port, operation, body):
    conn = http.client.HTTPConnection(host, port, timeout=5)
    raw = json.dumps(body).encode('utf-8')
    conn.request('POST', f'/api/{operation}', raw, {'Content-Type': 'application/json'})
    response = conn.getresponse()
    data = json.loads(response.read().decode('utf-8'))
    conn.close()
    return response.status, data


def call(port, operation, body):
    global STEP
    STEP += 1
    status, data = http_call('127.0.0.1', port, operation, body)
    tag = 'OK ' if status == 200 else 'ERR'
    print(f'[{STEP:02d}] {tag} POST /api/{operation}')
    if status != 200:
        print('      http', status, json.dumps(data, ensure_ascii=False))
    return data


def cli(db, operation, body):
    global STEP
    STEP += 1
    proc = subprocess.run([sys.executable, '-m', 'grass_yard', '--db', str(db), 'run', operation, '-'],
                          input=json.dumps(body), capture_output=True, text=True, env=ENV, cwd=ROOT)
    out = proc.stdout or proc.stderr
    data = json.loads(out)
    print(f'[{STEP:02d}] CLI {operation:9s} -> {data.get("status", data.get("delivery", data.get("registered", "ok")))}')
    if proc.returncode != 0:
        print('      exit', proc.returncode, json.dumps(data, ensure_ascii=False))
    return data


def probe(port):
    try:
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=2)
        conn.request('GET', '/healthz')
        response = conn.getresponse()
        ok = response.status == 200
        response.read()
        conn.close()
        return ok
    except Exception:
        return False


def start_server(db, port):
    log = open(STATE / f'server-{port}.log', 'w', encoding='utf-8')
    proc = subprocess.Popen([sys.executable, '-m', 'grass_yard', '--db', str(db),
                             'serve', '--host', '127.0.0.1', '--port', str(port)],
                            stdout=log, stderr=log, env=ENV, cwd=ROOT)
    for _ in range(50):
        if probe(port):
            return proc
        time.sleep(0.1)
    raise RuntimeError('server did not start')


def wait_health(port):
    for _ in range(50):
        if probe(port):
            return
        time.sleep(0.1)
    raise RuntimeError('health check failed')


def stop_server(proc):
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def main():
    primary_db = STATE / 'primary.sqlite3'
    parallel_db = STATE / 'parallel.sqlite3'
    for db in (primary_db, parallel_db):
        for suffix in ('', '-wal', '-shm'):
            p = Path(str(db) + suffix)
            if p.exists():
                p.unlink()
    import socket
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    sock.close()

    heading('PHASE A · 原始入口(HTTP)：S10 正常封袋接收，S12 诊断与对照证据')
    server = start_server(primary_db, port)
    try:
        call(port, 'register', load('register.json'))

        # --- evidence intake -------------------------------------------------
        call(port, 'weigh', load('weigh_gate.json'))
        call(port, 'weigh', load('weigh_recovery.json'))
        call(port, 'weigh', load('weigh_reserve.json'))
        call(port, 'sample', load('screen_hoppers.json'))
        # Two same-valued screening exhibits for S12.
        genuine = call(port, 'sample', load('screen_s12_r12.json'))
        neighbor = call(port, 'sample', load('screen_s12_neighbor.json'))

        heading('A.1 为什么两床筛表组成一样却不是同一种料')
        contrast = call(port, 'report', {'yard': YARD, 'bed': 'S10', 'against': 'S12', 'detail': True})
        show('S10 vs S12 对照（比例相同，绝对差不同）', contrast)
        s10 = call(port, 'report', {'yard': YARD, 'bed': 'S10'})
        s12 = call(port, 'report', {'yard': YARD, 'bed': 'S12'})
        show('S10 台账（closed）', {k: s10[k] for k in ('state', 'discrepancy_kg', 'screen_share')})
        show('S12 台账（unreconciled，20kg 待解释）',
             {k: s12[k] for k in ('state', 'discrepancy_kg', 'screen_share', 'weigh_return_summary')})

        heading('A.2 两份数值相同的筛程各自可溯源')
        ext = call(port, 'evidence', {'yard': YARD, 'extent': True})
        show('每床证据覆盖（delivery 列表）', ext)
        cmp = call(port, 'evidence', {'yard': YARD, 'kind': 'screen',
                                      'compare': ['s12-screen-r12', 's12-screen-neighbor']})
        show('两份对照：内容不同点（run 字段）', cmp)
        gen_doc = call(port, 'evidence', {'yard': YARD, 'kind': 'screen', 'delivery': 's12-screen-r12'})
        nb_doc = call(port, 'evidence', {'yard': YARD, 'kind': 'screen', 'delivery': 's12-screen-neighbor'})
        show('确属 S12/r12 的筛程摘要', {'delivery': 's12-screen-r12', 'sha256': gen_doc['sha256'],
                                      'runs': sorted({r['run'] for r in gen_doc['rows']})})
        show('隔壁 r10 筛程摘要', {'delivery': 's12-screen-neighbor', 'sha256': nb_doc['sha256'],
                                  'runs': sorted({r['run'] for r in nb_doc['rows']})})
        timeline = call(port, 'samples', {'yard': YARD, 'bed': 'S12', 'timeline': True})
        show('S12 实际采信的筛程（neighbor 被 wrong_run 排除）',
             {'editions': timeline['editions'], 'excluded': timeline['excluded']})

        heading('A.3 冲突/缺证不得把质量差自动算成某一粒级')
        raw = call(port, 'report', {'yard': YARD, 'bed': 'S12', 'raw': True})
        show('S12 真正原料组成（screen + recovery 分列）', raw)
        settle = call(port, 'report', {'yard': YARD, 'bed': 'S12', 'settlement': True})
        show('20kg 差额由合格回收凭单逐档解释', settle)
        reserve = call(port, 'evidence', {'yard': YARD, 'reserve': True})
        show('库内合格粗砂额度（最多 20kg）', reserve)

        heading('A.4 S10 封袋并由施工班接收')
        recipe = call(port, 'recipe', {'yard': YARD, 'bed': 'S10', 'work': 'court-east'})
        show('S10 配方校验', recipe)
        sealed = call(port, 'seal', {'yard': YARD, 'bag': 'east-bag', 'bed': 'S10', 'work': 'court-east'})
        show('S10 袋签内容', sealed)
        good_receipt = {'yard': YARD, 'bag': 'east-bag', 'seal': sealed['seal'], 'work': 'court-east',
                        'site': 'court-east', 'receipt': 'crew-east'}
        accepted = call(port, 'receive', good_receipt)
        show('施工班签收', accepted)
        site = call(port, 'ledger', {'yard': YARD, 'site': 'court-east'})
        show('现场台账（只计实际接收）', site)
        stock10 = call(port, 'ledger', {'yard': YARD, 'bed': 'S10', 'stock': True})
        show('S10 物料去向（入袋 100 / 留库 0）', stock10)

        heading('A.5 同一工单不能再封第二袋（含 S12 直封尝试）')
        again = call(port, 'seal', {'yard': YARD, 'bag': 'east-bag', 'bed': 'S10', 'work': 'court-east'})
        show('同袋同条款重发（幂等，返回原签）', {'status': again['status'], 'seal': again.get('seal')})
        plain_s12 = call(port, 'seal', {'yard': YARD, 'bag': 's12-plain', 'bed': 'S12', 'work': 'court-east'})
        show('S12 未分流直封被拒（unreconciled）', plain_s12)
        committed = call(port, 'seal', {'yard': YARD, 'bag': 's12-for-east', 'bed': 'S12',
                                        'work': 'court-east', 'divert_recovery': True})
        show('court-east 工单已被 S10 占用，S12 分流封袋也被拒', committed)
    finally:
        stop_server(server)

    heading('PHASE B · 重启后用原请求重送（HTTP），再用错误袋签/工单接收')
    server = start_server(primary_db, port)
    try:
        wait_health(port)
        # Replay every original request with the identical payload.
        call(port, 'register', load('register.json'))
        r1 = call(port, 'weigh', load('weigh_gate.json'))
        call(port, 'weigh', load('weigh_recovery.json'))
        call(port, 'weigh', load('weigh_reserve.json'))
        call(port, 'sample', load('screen_hoppers.json'))
        r2 = call(port, 'sample', load('screen_s12_r12.json'))
        call(port, 'sample', load('screen_s12_neighbor.json'))
        show('重送不重复计量（delivery replay 标记）', {'gate_tickets': r1['replay'], 's12_screen': r2['replay']})
        reseal = call(port, 'seal', {'yard': YARD, 'bag': 'east-bag', 'bed': 'S10', 'work': 'court-east'})
        show('重启后重封印得同一 seal', {'seal': reseal['seal'], 'status': reseal['status']})
        replay_receipt = call(port, 'receive', good_receipt)
        show('正确袋签重送接收（幂等，仍只有一次）', replay_receipt)

        for label, bad in [
            ('错误 seal', {**good_receipt, 'seal': 'deadbeefdeadbeef'}),
            ('错误工单', {**good_receipt, 'work': 'court-west'}),
            ('错误场地', {**good_receipt, 'site': 'court-west'}),
            ('冒用新签收号', {**good_receipt, 'receipt': 'crew-impostor'}),
        ]:
            outcome = call(port, 'receive', bad)
            show(f'拒绝接收 · {label}', outcome)
        site2 = call(port, 'ledger', {'yard': YARD, 'site': 'court-east'})
        show('最终现场台账：接收总量仍为 100kg，仅一袋一次', site2)
    finally:
        stop_server(server)

    heading('PHASE C · 并行账册(CLI)：S12 合格回收分流封袋 vs 隔壁筛程缺证拒封')
    cli(parallel_db, 'register', load('register.json'))
    cli(parallel_db, 'weigh', load('weigh_gate.json'))
    cli(parallel_db, 'sample', load('screen_hoppers.json'))
    cli(parallel_db, 'weigh', load('weigh_reserve.json'))

    # C.1 wrong-run voucher: same 20kg but no valid proof for S12 -> must not seal.
    cli(parallel_db, 'weigh', load('weigh_recovery_wrong.json'))
    no_proof = cli(parallel_db, 'report', {'yard': YARD, 'bed': 'S12', 'settlement': True})
    show('隔壁筛程凭单：20kg 无法解释 S12 差额', no_proof)
    blocked = cli(parallel_db, 'seal', {'yard': YARD, 'bag': 'p-no-proof', 'bed': 'S12',
                                        'work': 'court-east', 'divert_recovery': True})
    show('缺证时分流封袋被拒', blocked)

    # C.2 a corrected edition-2 voucher (real r12 recovery) supersedes the conflict.
    cli(parallel_db, 'weigh', load('weigh_recovery_ed2.json'))
    settled = cli(parallel_db, 'report', {'yard': YARD, 'bed': 'S12', 'settlement': True})
    show('有效回收单（第2版）后差额逐档结清', settled)
    p_sealed = cli(parallel_db, 'seal', {'yard': YARD, 'bag': 'east-followup', 'bed': 'S12',
                                         'work': 'court-east-2', 'divert_recovery': True})
    show('S12 分流袋签（入袋只含筛程 100kg，细料 10%）', p_sealed)
    p_receipt = {'yard': YARD, 'bag': 'east-followup', 'seal': p_sealed['seal'], 'work': 'court-east-2',
                 'site': 'court-east', 'receipt': 'crew-east-2'}
    p_accept = cli(parallel_db, 'receive', p_receipt)
    show('施工班签收 S12 分流袋', p_accept)
    p_stock = cli(parallel_db, 'ledger', {'yard': YARD, 'bed': 'S12', 'stock': True})
    show('S12 去向：入袋 100kg（筛程）+ 留库 20kg 细料（回收来源）', p_stock)
    p_verify = cli(parallel_db, 'ledger', {'yard': YARD, 'receipt': 'crew-east-2', 'verify': True})
    show('签收单复核', p_verify)
    p_replay = cli(parallel_db, 'receive', p_receipt)
    show('CLI 重送同一签收（幂等）', p_replay)

    heading('PHASE D · 汇总')
    final_site = json.loads(subprocess.run(
        [sys.executable, '-m', 'grass_yard', '--db', str(primary_db), 'run', 'ledger', '-'],
        input=json.dumps({'yard': YARD, 'site': 'court-east'}), capture_output=True, text=True,
        env=ENV, cwd=ROOT).stdout)
    show('主账册 court-east 现场', final_site)
    print('\n场景执行完毕。')


if __name__ == '__main__':
    main()
