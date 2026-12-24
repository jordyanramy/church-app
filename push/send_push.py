"""يبعت إشعارات Web Push للأجهزة المشتركة حتى والبرنامج مقفول.
بيشتغل من GitHub Actions كل 5 دقايق. مفيش فيه أي أسرار: الأسرار بتيجي من متغيرات البيئة."""
import json, os, sys, time
import requests
from pywebpush import webpush, WebPushException

DB = os.environ['FIREBASE_DB_URL'].rstrip('/')
ROOM = os.environ['ROOM']
VAPID_KEY = os.environ['VAPID_PRIVATE_KEY']
VAPID_SUB = os.environ.get('VAPID_SUBJECT', 'mailto:jordyanramy@users.noreply.github.com')
BASE = f'{DB}/rooms/{ROOM}'
MAX_AGE_MS = 48 * 3600 * 1000      # مانبعتش إشعارات أقدم من يومين
KEEP_PUSHED_MS = 14 * 24 * 3600 * 1000

def get(path):
    r = requests.get(f'{BASE}/{path}.json', timeout=30); r.raise_for_status(); return r.json()
def put(path, val):
    requests.put(f'{BASE}/{path}.json', data=json.dumps(val), timeout=30).raise_for_status()
def delete(path):
    requests.delete(f'{BASE}/{path}.json', timeout=30)

def dec(k):  # مفاتيح فايربيز المشفرة بالبرنامج (%2E ... إلخ)
    import re
    return re.sub(r'%([0-9A-F]{2})', lambda m: chr(int(m.group(1), 16)), k)

def is_for(n, u):
    """نفس قاعدة notifForMe في البرنامج"""
    if n.get('byPhone') and n.get('byPhone') == u.get('phone'): return False
    if n.get('toPhone'): return n['toPhone'] == u.get('phone')
    if n.get('target') == 'admins': return u.get('role') == 'admin'
    if n.get('toChorus') and u.get('chorus') != n['toChorus']: return False
    t = n.get('target'); r = u.get('role')
    return t == 'all' or (t == 'deacons' and r == 'deacon') or (t == 'servants' and r == 'servant')

def main():
    data = get('data') or {}
    notifs = data.get('notifications') or {}
    if isinstance(notifs, list): notifs = {str(i): x for i, x in enumerate(notifs) if x}
    users_raw = data.get('registeredUsers') or {}
    users = {u.get('phone'): u for u in users_raw.values() if isinstance(u, dict)}
    subs = get('subs') or {}
    pushed = get('pushed')
    now_ms = int(time.time() * 1000)

    if pushed is None:                       # أول تشغيل: نعتبر الإشعارات القديمة اتبعتت (مانغرقش الناس)
        init = {'_init': now_ms}
        for k in notifs: init[k] = now_ms
        put('pushed', init)
        print(f'first run: marked {len(notifs)} existing notifications as done')
        return
    pushed = pushed or {}

    sent = failed = removed = 0
    for key, n in sorted(notifs.items()):
        state = pushed.get(key)
        if not isinstance(n, dict) or (state is not None and not isinstance(state, dict)): continue   # اتبعت خلاص
        todo = state.get('todo') if isinstance(state, dict) else None      # لسه فيه أجهزة محتاجة إعادة محاولة
        tries = state.get('tries', 0) if isinstance(state, dict) else 0
        remaining = []
        try: age = now_ms - int(n.get('id', key))
        except Exception: age = 0
        if age > MAX_AGE_MS:
            put(f'pushed/{key}', now_ms); continue
        payload = json.dumps({'title': n.get('title', 'ني أنجلوس'), 'body': n.get('body', ''), 'tag': 'n-' + str(n.get('id', key))}, ensure_ascii=False)
        for sk, rec in subs.items():
            if not isinstance(rec, dict) or 'sub' not in rec: continue
            if todo is not None and sk not in todo: continue
            u = users.get(rec.get('phone'))
            if not u or not is_for(n, u): continue
            try:
                webpush(subscription_info=rec['sub'], data=payload, vapid_private_key=VAPID_KEY, vapid_claims={'sub': VAPID_SUB}, ttl=86400)
                sent += 1
            except WebPushException as e:
                code = getattr(e.response, 'status_code', None)
                if code in (404, 410):
                    delete(f'subs/{sk}'); removed += 1
                else:
                    failed += 1; remaining.append(sk); print('push failed, status', code, file=sys.stderr)   # مفيش أرقام في السجل العام
            except Exception as e:
                failed += 1; remaining.append(sk); print('push error', type(e).__name__, file=sys.stderr)
        if remaining and tries + 1 < 6:      # فشل مؤقت: نعيد المحاولة في التشغيل الجاي للأجهزة دي بس
            put(f'pushed/{key}', {'t': now_ms, 'todo': remaining, 'tries': tries + 1})
        else:
            put(f'pushed/{key}', now_ms)
    for k, t in list(pushed.items()):        # تنظيف السجل القديم
        ts = t.get('t') if isinstance(t, dict) else t
        if k != '_init' and isinstance(ts, (int, float)) and not isinstance(t, dict) and now_ms - ts > KEEP_PUSHED_MS: delete(f'pushed/{k}')
    print(f'done: sent={sent} failed={failed} expired_subs_removed={removed}')

if __name__ == '__main__':
    try:
        main()
    except Exception as e:      # السجلات عامة: نطبع نوع الخطأ بس، من غير روابط أو بيانات
        print('error:', type(e).__name__, getattr(getattr(e, 'response', None), 'status_code', ''), file=sys.stderr)
        sys.exit(1)
