import { useEffect, useMemo, useState } from 'react';
import { api, ApiError } from './lib/api';
import ReservationConversation from './ReservationConversation';

type Listing = {id:number;headline:string;property_title?:string;status?:string};
type Allocation = {quantity:number;resource_code?:string;accommodation_type?:string;resource_kind?:string};
type Reservation = {id:number;listing_headline?:string;customer_id:number;start_date:string;end_date:string;status:string;quoted_total:string;currency:string;expires_at?:string;allocations?:Allocation[];created_at?:string};
function errorText(e:unknown){return e instanceof ApiError?e.message:e instanceof Error?e.message:'Unable to load provider reservations.'}
function fmtMoney(v:string,c='GHS'){return new Intl.NumberFormat('en-GH',{style:'currency',currency:c,maximumFractionDigits:2}).format(Number(v||0))}
export default function ProviderReservations(){
 const [listings,setListings]=useState<Listing[]>([]),[listingId,setListingId]=useState(''),[reservations,setReservations]=useState<Reservation[]>([]);
 const [loading,setLoading]=useState(false),[listingLoading,setListingLoading]=useState(true),[error,setError]=useState(''),[filter,setFilter]=useState('all'),[busy,setBusy]=useState<number|null>(null),[conversationId,setConversationId]=useState<number|null>(null);
 useEffect(()=>{api.get<Listing[]|{results:Listing[]}>('/property/listings/my/').then(d=>{const rows=Array.isArray(d)?d:d.results||[];setListings(rows);if(rows.length)setListingId(String(rows[0].id));}).catch(e=>setError(errorText(e))).finally(()=>setListingLoading(false));},[]);
 useEffect(()=>{if(!listingId)return;setLoading(true);setError('');api.get<Reservation[]|{results:Reservation[]}>(`/booking/listings/${listingId}/reservations/`).then(d=>setReservations(Array.isArray(d)?d:d.results||[])).catch(e=>setError(errorText(e))).finally(()=>setLoading(false));},[listingId]);
 const filtered=useMemo(()=>reservations.filter(r=>filter==='all'||r.status===filter),[reservations,filter]);
 async function loadReservations(id:string){const d=await api.get<Reservation[]|{results:Reservation[]}>(`/booking/listings/${id}/reservations/`);return Array.isArray(d)?d:d.results||[];}
 async function action(id:number,kind:'reject'|'cancel'){
  const promptText=kind==='reject'?'Reject this temporary reservation hold?':'Cancel this confirmed reservation?';
  if(!window.confirm(promptText))return;
  setBusy(id);setError('');
  try{await api.post(`/booking/reservations/${id}/${kind==='reject'?'reject':'cancel'}/`,kind==='reject'?{note:'Rejected by listing manager'}:{});setReservations(await loadReservations(listingId));}
  catch(e){setError(errorText(e));}finally{setBusy(null);}
 }
 const count=(status:string)=>reservations.filter(r=>r.status===status).length;
 return <section className="provider-reservations">
  <div className="provider-reservations-head"><div><p className="eyebrow">Provider tools</p><h2>Reservation inbox</h2><p className="muted">Review requests and manage stays for listings you control.</p></div><div className="provider-stats"><span><strong>{count('held')}</strong><small>Pending holds</small></span><span><strong>{count('confirmed')}</strong><small>Confirmed</small></span></div></div>
  {listingLoading?<p className="muted">Loading your listings…</p>:listings.length===0?<div className="explore-empty"><strong>No listings found</strong><p>Create a listing and configure its inventory to receive reservations.</p></div>:<div className="provider-toolbar"><label>Listing<select value={listingId} onChange={e=>setListingId(e.target.value)}>{listings.map(l=><option key={l.id} value={l.id}>{l.headline||l.property_title||`Listing #${l.id}`} · {l.status||'listing'}</option>)}</select></label><label>Status<select value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">All reservations</option><option value="held">Temporary holds</option><option value="confirmed">Confirmed</option><option value="cancelled">Cancelled</option><option value="rejected">Rejected</option><option value="expired">Expired</option></select></label></div>}
  {error&&<p className="availability-error" role="alert">{error}</p>}
  {loading?<p className="muted">Loading reservation inbox…</p>:listingId&&filtered.length===0?<div className="explore-empty"><strong>No reservations in this view</strong><p>New reservation activity for this listing will appear here.</p></div>:<div className="provider-reservation-list">{filtered.map(r=><article className="provider-reservation" key={r.id}><div className="provider-reservation-main"><div><span className="booking-status">{r.status}</span><h3>Reservation #{r.id}</h3><small>Customer #{r.customer_id} · Submitted {r.created_at?new Date(r.created_at).toLocaleDateString():'—'}</small></div><strong>{fmtMoney(r.quoted_total,r.currency)}</strong></div><div className="provider-reservation-details"><span><small>Check-in</small><strong>{r.start_date}</strong></span><span><small>Check-out</small><strong>{r.end_date}</strong></span><span><small>Units</small><strong>{(r.allocations||[]).reduce((sum,a)=>sum+a.quantity,0)||1}</strong></span><span><small>Accommodation</small><strong>{(r.allocations||[]).map(a=>a.accommodation_type||a.resource_code).filter(Boolean).join(', ')||'Inventory item'}</strong></span></div><div className="provider-actions"><button className="message-provider-button" onClick={()=>setConversationId(r.id)}>Open conversation →</button></div>{r.status==='held'&&<div className="provider-actions"><button className="danger-outline" disabled={busy===r.id} onClick={()=>action(r.id,'reject')}>{busy===r.id?'Working…':'Reject hold'}</button><small>Customers confirm their own holds. Reject only if the inventory cannot be honoured.</small></div>}{r.status==='confirmed'&&<div className="provider-actions"><button className="danger-outline" disabled={busy===r.id} onClick={()=>action(r.id,'cancel')}>{busy===r.id?'Working…':'Cancel reservation'}</button><small>Cancellation is recorded in the reservation history.</small></div>}</article>)}</div>}
  {conversationId!==null&&<ReservationConversation reservationId={conversationId} onClose={()=>setConversationId(null)}/>}
 </section>;
}
