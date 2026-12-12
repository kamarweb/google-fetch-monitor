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
        except requests.Timeout: result='UNKNOWN: API request timeout'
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
        r=requests.post(cfg('FONNTE_API_URL'),headers={'Authorization':cfg('FONNTE_TOKEN')},data={'target':target,'message':message,'countryCode':cfg('FONNTE_COUNTRY_CODE'),'delay':cfg('FONNTE_DELAY'),'connectOnly':'true','preview':str(flag('FONNTE_LINK_PREVIEW')).lower()},timeout=float(cfg('FONNTE_TIMEOUT_SECONDS')))
        return r.ok and r.json().get('status') is True
    except (requests.RequestException,ValueError): return False

def should_alert(old,new):
    if new=='PASS': return bool(old and old!='PASS' and flag('ALERT_ON_RECOVERY'))
    enabled=flag('ALERT_ON_SYSTEM_ERROR') if new.startswith('UNKNOWN') else flag('ALERT_ON_ERROR')
    return enabled and (old!=new or not flag('SUPPRESS_DUPLICATE_ALERTS'))

from http import HTTPStatus

def stamp(now):
    return now.strftime('%d %b %Y, %H:%M %Z')

def label(status):
    if status == 'PASS': return 'Passed'
    if not status: return 'Not checked'
    if status.startswith('UNKNOWN'): return 'Inconclusive'
    if status.startswith('HTTP ') and status[5:].isdigit():
        try: return f'{status[5:]} {HTTPStatus(int(status[5:])).phrase}'
        except ValueError: return status
    return status

def action(status):
    return {
        'HTTP 401':'Review authentication requirements.',
        'HTTP 403':'Review firewall, WAF, and CDN access restrictions.',
        'HTTP 404':'Verify URL availability and routing configuration.',
        'HTTP 429':'Review rate-limiting configurations.',
        'HTTP 500':'Investigate internal server errors.',
        'HTTP 502':'Review upstream server connectivity.',
        'HTTP 503':'Check server availability and capacity.',
        'HTTP 504':'Investigate upstream server response time.'
    }.get(status, 'Review HTTP response and server access logs.')

def header(icon, subtitle):
    return f"{icon} *{cfg('NOTIFICATION_TITLE')}*\n_{subtitle}_\n"

def alert_message(client,url,old,new,now):
    details=f"\n*Client:* {client}\n*URL:* {url}\n*Previous Status:* {label(old)}\n*Current Status:* {label(new)}"
    if new == 'PASS':
        system=bool(old and old.startswith('UNKNOWN'))
        msg=header('✅','Monitoring Check Restored' if system else 'Website Access Restored')+details
        msg+=f"\n*Recovered at:* {stamp(now)}\n\nThe PageSpeed Insights HTTP audit passed. "
        msg+='The previous check was inconclusive, not a confirmed outage.' if system else 'No immediate action is required based on this check.'
    elif new.startswith('UNKNOWN'):
        msg=header('⚠️','Monitoring Execution Issue')+details
        msg+=f"\n*Reason:* {new.partition(': ')[2]}\n*Retry Attempts:* {cfg('MAX_RETRIES')}\n*Detected at:* {stamp(now)}\n\nWebsite access could not be confirmed.\n\n*Recommended Action*\nReview API response and monitoring execution logs."
    else:
        msg=header('🚨','HTTP Error Detected')+details
        msg+=f"\n*Detected at:* {stamp(now)}\n\n*Potential Impact*\nThe PageSpeed Insights fetch encountered an HTTP error. Search crawler access may be affected; verify separately.\n\n*Recommended Action*\n{action(new)}"
    return msg+'\n\n_Source: Google PageSpeed Insights / Lighthouse_'

def summary_message(rows,now,manual=False):
    passed=sum(r[2]=='PASS' for r in rows)
    unknown=sum(r[2].startswith('UNKNOWN') for r in rows)
    failed=len(rows)-passed-unknown
    groups={}
    for client,url,status in rows: groups.setdefault(client,[]).append((url,status))
    rate=f'{passed/len(rows):.2%}' if rows else 'N/A'
    msg=header('📊','Manual Monitoring Summary' if manual else 'Daily Monitoring Summary')+f"\n*Date:* {stamp(now)}\n\n*Monitoring Overview*\n• Total Clients: {len(groups)}\n• Monitored URLs: {len(rows)}\n• Successful: {passed}\n• Failed: {failed}\n• Inconclusive: {unknown}\n• Success Rate: {rate}\n\n*Monitoring Details*"
    for client,items in groups.items():
        msg+=f'\n\n*{client}*'
        for url,status in items:
            icon='🟢' if status=='PASS' else '🟡' if status.startswith('UNKNOWN') else '🔴'
            msg+=f'\n{icon} {label(status)}\n{url}'
    msg+='\n\n*Action Required*\n'
    msg+=('Investigate flagged HTTP errors and inconclusive checks.' if failed or unknown else 'No issues detected in this check.')
    return msg+'\n\n_Source: Google PageSpeed Insights / Lighthouse_'

def main():
    recipients=targets(); clients=json.loads(cfg('MONITOR_URLS')); now=datetime.now(ZoneInfo(cfg('TIMEZONE')))
    state=json.loads(STATE.read_text()) if STATE.exists() else {}
    mode=os.environ['RUN_MODE']; manual=os.environ['GITHUB_EVENT_NAME']=='workflow_dispatch' and mode=='monitor'
    if mode=='notification_test':
        results=[send(t,header('✅','Notification Test')+f'\nFonnte notification accepted for testing. No website check performed.\n*Time:* {stamp(now)}') for t in recipients]
        if not all(results): raise SystemExit('Notification test failed for one or more recipients')
        print('Notification test accepted'); return
    due=manual or now.timestamp()-state.get('last_run',0)>=float(cfg('MONITOR_INTERVAL_HOURS'))*3600
    if not due: print('Not due'); return
    rows=[]; errors=False; alerts=state.setdefault('alerts',{})
    for client in clients:
        for url in client['urls']:
            result=check(url); rows.append((client['client'],url,result))
            print(f'URL #{len(rows)}: {result}')
            for target in recipients:
                k=hashlib.sha256(json.dumps([target,client['client'],url]).encode()).hexdigest()
                old=alerts.get(k)
                if should_alert(old,result):
                    msg=alert_message(client['client'],url,old,result,datetime.now(now.tzinfo))
                    if not send(target,msg): errors=True; continue
                alerts[k]=result
    summary_due=flag('ENABLE_DAILY_SUMMARY') and now.strftime('%H:%M')>=cfg('DAILY_SUMMARY_TIME')
    if manual or summary_due:
        summaries=state.setdefault('summaries',{})
        for target,channel in recipients.items():
            k=hashlib.sha256(target.encode()).hexdigest()
            daily_pending=summary_due and channel=='GROUP' and summaries.get(k)!=str(now.date())
            if manual or daily_pending:
                if send(target,summary_message(rows,datetime.now(now.tzinfo),manual=manual)):
                    print(f'{channel}: monitoring summary accepted')
                    if daily_pending: summaries[k]=str(now.date())
                else: errors=True
    print(f'Monitoring completed: {len(rows)} URLs; {sum(r[2]=="PASS" for r in rows)} passed; {sum(r[2].startswith("UNKNOWN") for r in rows)} inconclusive')
    if not errors: state['last_run']=now.timestamp()
    STATE.write_text(json.dumps(state,indent=2)+'\n')
    if errors: raise SystemExit('One or more notifications failed; will retry on next trigger')

if __name__=='__main__': main()
