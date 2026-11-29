import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { api, ApiError } from './lib/api';

type Message = {id:number;reservation:number;sender_id:number;sender_username:string;body:string;created_at:string};
type MessagePage = {results:Message[];has_more:boolean;next_before:number|null;unread_count:number;read_through_message_id:number|null;counterparty_read_through_message_id:number|null};
type ReadReceipt = {unread_count:number;read_through_message_id:number|null};
function errorText(error:unknown){return error instanceof ApiError?error.message:error instanceof Error?error.message:'Could not load this conversation.'}
function mergeMessages(current:Message[], incoming:Message[]){
 const byId=new Map(current.map(message=>[message.id,message]));
 for(const message of incoming)byId.set(message.id,message);
 return [...byId.values()].sort((a,b)=>a.id-b.id);
}

export default function ReservationConversation({reservationId,onClose}:{reservationId:number;onClose?:()=>void}){
 const [messages,setMessages]=useState<Message[]>([]);
 const [body,setBody]=useState('');
 const [loading,setLoading]=useState(true);
 const [loadingOlder,setLoadingOlder]=useState(false);
 const [hasOlder,setHasOlder]=useState(false);
 const [olderCursor,setOlderCursor]=useState<number|null>(null);
 const [sending,setSending]=useState(false);
 const [error,setError]=useState('');
 const [currentUserId,setCurrentUserId]=useState<number|null>(null);
 const [unreadCount,setUnreadCount]=useState(0);
 const [counterpartyReadThroughId,setCounterpartyReadThroughId]=useState<number|null>(null);
 const [receiptError,setReceiptError]=useState('');

 const loadLatest=useCallback(async()=>{
  try{
   const page=await api.get<MessagePage>(`/booking/reservations/${reservationId}/messages/`);
   setMessages(rows=>mergeMessages(rows,page.results));
   setHasOlder(page.has_more);
   setOlderCursor(page.next_before);
   setUnreadCount(page.unread_count);
   setCounterpartyReadThroughId(page.counterparty_read_through_message_id);
   setError('');
   if(page.results.length){
    try{
     const receipt=await api.post<ReadReceipt>(`/booking/reservations/${reservationId}/messages/read/`,{last_read_message_id:page.results[page.results.length-1].id});
     setUnreadCount(receipt.unread_count);
     setReceiptError('');
    }catch(e){setReceiptError(errorText(e));}
   }
  }catch(e){setError(errorText(e));}
  finally{setLoading(false);}
 },[reservationId]);

 const loadOlder=useCallback(async()=>{
  if(!olderCursor||loadingOlder)return;
  setLoadingOlder(true);setError('');
  try{
   const page=await api.get<MessagePage>(`/booking/reservations/${reservationId}/messages/?before=${olderCursor}`);
   setMessages(rows=>mergeMessages(rows,page.results));
   setHasOlder(page.has_more);
   setOlderCursor(page.next_before);
  }catch(e){setError(errorText(e));}
  finally{setLoadingOlder(false);}
 },[loadingOlder,olderCursor,reservationId]);

 useEffect(()=>{setMessages([]);setLoading(true);setUnreadCount(0);loadLatest();const timer=window.setInterval(loadLatest,15000);return()=>window.clearInterval(timer);},[loadLatest]);
 useEffect(()=>{api.get<Array<{id:number}>|{id:number}>('/accounts/profile/view_details/').then(profile=>{const current=Array.isArray(profile)?profile[0]:profile;if(current?.id)setCurrentUserId(Number(current.id));}).catch(()=>{});},[]);

 const ownMessagesReadByCounterparty = counterpartyReadThroughId===null?[]:messages.filter(message=>currentUserId===message.sender_id&&message.id<=counterpartyReadThroughId);
 const seenMessageId = ownMessagesReadByCounterparty.length?ownMessagesReadByCounterparty[ownMessagesReadByCounterparty.length-1].id:null;

 async function send(event:FormEvent){
  event.preventDefault();const text=body.trim();if(!text||sending)return;
  setSending(true);setError('');
  try{const created=await api.post<Message>(`/booking/reservations/${reservationId}/messages/`,{body:text});setMessages(rows=>mergeMessages(rows,[created]));setBody('');}
  catch(e){setError(errorText(e));}
  finally{setSending(false);}
 }
 return <section className="reservation-chat" aria-label={`Conversation for reservation ${reservationId}`}>
  <header className="reservation-chat-head"><div><p className="eyebrow">Private conversation</p><h3>Reservation #{reservationId}</h3><small>Only the guest and authorised listing provider can read these messages.</small><small className="chat-read-status">{unreadCount>0?`${unreadCount} unread message${unreadCount===1?'':'s'}`:'All caught up · read status synced'} </small></div>{onClose&&<button type="button" className="chat-close" onClick={onClose}>Close ×</button>}</header>
  <div className="reservation-chat-messages" aria-live="polite">
   {hasOlder&&<button type="button" className="chat-load-older" onClick={loadOlder} disabled={loadingOlder}>{loadingOlder?'Loading…':'Load older messages'}</button>}
   {loading?<p className="muted">Loading messages…</p>:messages.length===0?<div className="chat-empty"><strong>Start the conversation</strong><p>Ask a question about arrival, facilities or your reservation.</p></div>:messages.map(message=><article className={`chat-message ${currentUserId===message.sender_id?'mine':'theirs'}`} key={message.id}><div className="chat-message-meta"><strong>{currentUserId===message.sender_id?'You':message.sender_username}</strong><time>{new Date(message.created_at).toLocaleString()}</time></div><p>{message.body}</p>{message.id===seenMessageId&&<small className="chat-message-seen" aria-label="Seen by the other participant">Seen</small>}</article>)}
  </div>
  {error&&<p className="availability-error" role="alert">{error}</p>}
  {receiptError&&<p className="availability-error" role="status">Messages loaded, but read status could not be synced: {receiptError}</p>}
  <form className="reservation-chat-compose" onSubmit={send}><textarea value={body} onChange={e=>setBody(e.target.value)} maxLength={4000} rows={3} placeholder="Write a message…" aria-label="Message" required/><div><small>{body.length}/4000 · Messages refresh automatically</small><button type="submit" disabled={!body.trim()||sending}>{sending?'Sending…':'Send message →'}</button></div></form>
 </section>;
}
