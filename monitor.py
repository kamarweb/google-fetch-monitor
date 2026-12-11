import os, json, re, time, hashlib
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import requests

STATE = Path('state.json')
def cfg(n):
    v=os.environ.get(n,'').strip()
    if not v: raise ValueError('Missing secret: '+n)
    return v

def flag(n):
    v=cfg(n).lower()
    if v not in ('true','false'): raise ValueError('Invalid boolean: '+n)
    return v=='true'

def parse(data):
    l=data.get('lighthouseResult',{})
    a=l.get('audits',{}).get('http-status-code',{})
    if a.get('scoreDisplayMode') in ('error','notApplicable','manual'): return 'UNKNOWN: audit unavailable'
    if a.get('score')==0:
        m=re.search(r'\b[45]\d\d\b',str(a.get('displayValue','')))
        return 'HTTP '+m.group() if m else 'HTTP audit failed'
    if l.get('runtimeError'): return 'UNKNOWN: runtime error'
    if a.get('score')==1: return 'PASS'
    return 'UNKNOWN: audit unavailable'

def check(url):
    for attempt in range(int(cfg('MAX_RETRIES'))+1):
        try:
            r=requests.get(cfg('PAGESPEED_API_URL'),params={'url':url,'key':cfg('PAGESPEED_API_KEY'),'strategy':cfg('TEST_STRATEGY'),'category':cfg('TEST_CATEGORY'),'locale':cfg('TEST_LOCALE')},timeout=float(cfg('API_TIMEOUT_SECONDS')))
            result=parse(r.json()) if r.ok else 'UNKNOWN: API HTTP '+str(r.status_code)
        except (requests.RequestException,ValueError): result='UNKNOWN: request failed'
        if not result.startswith('UNKNOWN'): return result
        if attempt<int(cfg('MAX_RETRIES')): time.sleep(float(cfg('RETRY_DELAY_SECONDS')))
    return result

def targets():
    out={}
    for channel in ('GROUP','PERSONAL'):
        if flag('ENABLE_'+channel+'_NOTIFICATION'):
            for t in cfg('FONNTE_'+channel+'_TARGETS').split(','):
                if t.strip(): out[t.strip()]=channel
    if not out: raise ValueError('No enabled recipients')
    return out

def send(target,message):
    try:
        r=requests.post(cfg('FONNTE_API_URL'),headers={'Authorization':cfg('FONNTE_TOKEN')},data={'target':target,'message':message,'countryCode':cfg('FONNTE_COUNTRY_CODE'),'delay':cfg('FONNTE_DELAY'),'connectOnly':'true'},timeout=float(cfg('FONNTE_TIMEOUT_SECONDS')))
        return r.ok and r.json().get('status') is True
    except (requests.RequestException,ValueError): return False

def should_alert(old,new):
    if new=='PASS': return bool(old and old!='PASS' and flag('ALERT_ON_RECOVERY'))
    enabled=flag('ALERT_ON_SYSTEM_ERROR') if new.startswith('UNKNOWN') else flag('ALERT_ON_ERROR')
    return enabled and (old!=new or not flag('SUPPRESS_DUPLICATE_ALERTS'))

def main():
    recipients=targets(); clients=json.loads(cfg('MONITOR_URLS')); now=datetime.now(ZoneInfo(cfg('TIMEZONE')))
    state=json.loads(STATE.read_text()) if STATE.exists() else {}
    mode=os.environ['RUN_MODE']; manual=os.environ['GITHUB_EVENT_NAME']=='workflow_dispatch'
    if mode=='notification_test':
        results=[send(t,cfg('NOTIFICATION_TITLE')+'\nNotification test (no website check).') for t in recipients]
        if not all(results): raise SystemExit('Notification test failed for one or more recipients')
        print('Notification test accepted'); return
    due=manual or now.timestamp()-state.get('last_run',0)>=float(cfg('MONITOR_INTERVAL_HOURS'))*3600
    if not due: print('Not due'); return
    rows=[]; errors=False; alerts=state.setdefault('alerts',{})
    for client in clients:
        for url in client['urls']:
            result=check(url); rows.append(f"{client['client']} | {url}\n{result}")
            print(f'URL #{len(rows)}: {result}')
            for target in recipients:
                k=hashlib.sha256(json.dumps([target,client['client'],url]).encode()).hexdigest()
                old=alerts.get(k)
                if should_alert(old,result):
                    msg=f"{cfg('NOTIFICATION_TITLE')}\n{client['client']}\n{url}\nPrevious: {old or 'Not checked'}\nCurrent: {result}\nSource: PageSpeed Insights / Lighthouse\n{now.isoformat(timespec='minutes')}"
                    if not send(target,msg): errors=True; continue
                alerts[k]=result
    summary_due=flag('ENABLE_DAILY_SUMMARY') and now.strftime('%H:%M')>=cfg('DAILY_SUMMARY_TIME')
    if summary_due:
        summaries=state.setdefault('summaries',{})
        for target,channel in recipients.items():
            k=hashlib.sha256(target.encode()).hexdigest()
            if channel=='GROUP' and summaries.get(k)!=str(now.date()):
                if send(target,cfg('NOTIFICATION_TITLE')+'\nDaily summary\n'+'\n'.join(rows)): summaries[k]=str(now.date())
                else: errors=True
    if not errors: state['last_run']=now.timestamp()
    STATE.write_text(json.dumps(state,indent=2)+'\n')
    if errors: raise SystemExit('One or more notifications failed; will retry on next trigger')

if __name__=='__main__': main()
