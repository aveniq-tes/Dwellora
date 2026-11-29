import { useCallback, useEffect, useState } from 'react';
import { api, ApiError } from './lib/api';

type Notification = {
  id:number;
  event_type:string;
  title:string;
  reservation_id:number;
  message_id:number|null;
  sender_username:string;
  message_preview:string;
  created_at:string;
  read_at:string|null;
};
type InboxPage = {results:Notification[];has_more:boolean;next_before:number|null;unread_count:number};

function errorText(error:unknown) {
  return error instanceof ApiError ? error.message : error instanceof Error ? error.message : 'Could not load notifications.';
}

export default function NotificationInbox({onOpenReservation}:{onOpenReservation:(reservationId:number)=>void}) {
  const [open,setOpen]=useState(false);
  const [items,setItems]=useState<Notification[]>([]);
  const [unread,setUnread]=useState(0);
  const [loading,setLoading]=useState(false);
  const [error,setError]=useState('');
  const [cursor,setCursor]=useState<number|null>(null);
  const [hasMore,setHasMore]=useState(false);
  const [busyId,setBusyId]=useState<number|null>(null);

  const load=useCallback(async()=>{
    setLoading(true);
    try {
      const page=await api.get<InboxPage>('/booking/notifications/');
      setItems(page.results);
      setUnread(page.unread_count);
      setCursor(page.next_before);
      setHasMore(page.has_more);
      setError('');
    } catch(caught) { setError(errorText(caught)); }
    finally { setLoading(false); }
  },[]);

  useEffect(()=>{
    load();
    const timer=window.setInterval(load,30000);
    return ()=>window.clearInterval(timer);
  },[load]);

  async function loadOlder() {
    if(!cursor||loading)return;
    setLoading(true);
    try {
      const page=await api.get<InboxPage>(`/booking/notifications/?before=${cursor}`);
      setItems(current=>[...current,...page.results.filter(item=>!current.some(existing=>existing.id===item.id))]);
      setCursor(page.next_before);
      setHasMore(page.has_more);
    } catch(caught) { setError(errorText(caught)); }
    finally { setLoading(false); }
  }

  async function openNotification(item:Notification) {
    setBusyId(item.id);
    try {
      if(!item.read_at) {
        await api.post<{id:number;read_at:string}>(`/booking/notifications/${item.id}/read/`,{});
        setItems(current=>current.map(row=>row.id===item.id?{...row,read_at:new Date().toISOString()}:row));
        setUnread(value=>Math.max(0,value-1));
      }
      setOpen(false);
      onOpenReservation(item.reservation_id);
    } catch(caught) { setError(errorText(caught)); }
    finally { setBusyId(null); }
  }

  return <div className="notification-inbox">
    <button type="button" className="notification-bell" aria-label={`Notifications, ${unread} unread`} aria-expanded={open} onClick={()=>setOpen(value=>!value)}>
      <span aria-hidden="true">🔔</span>{unread>0&&<b>{unread>99?'99+':unread}</b>}
    </button>
    {open&&<section className="notification-popover" aria-label="Notification inbox">
      <header><div><p className="eyebrow">YOUR INBOX</p><h2>Notifications</h2></div><button type="button" className="notification-refresh" onClick={load} disabled={loading}>Refresh</button></header>
      {error&&<p className="notification-error" role="alert">{error}</p>}
      {loading&&items.length===0?<p className="notification-empty">Loading your inbox…</p>:items.length===0?<div className="notification-empty"><strong>You’re all caught up</strong><p>Reservation updates and messages will appear here.</p></div>:<div className="notification-list">
        {items.map(item=><button type="button" key={item.id} className={`notification-item ${item.read_at?'':'unread'}`} onClick={()=>openNotification(item)} disabled={busyId===item.id}>
          <span className="notification-avatar" aria-hidden="true">{item.sender_username.slice(0,1).toUpperCase()}</span>
          <span className="notification-copy"><strong>{item.title}</strong><span>{item.event_type==='message_received'?`${item.sender_username}: ${item.message_preview}`:item.message_preview}</span><small>Reservation #{item.reservation_id} · {new Date(item.created_at).toLocaleString()}</small></span>
          {!item.read_at&&<i aria-label="Unread"/>}
        </button>)}
      </div>}
      {hasMore&&<button type="button" className="notification-more" onClick={loadOlder} disabled={loading}>{loading?'Loading…':'Load older notifications'}</button>}
    </section>}
  </div>;
}
