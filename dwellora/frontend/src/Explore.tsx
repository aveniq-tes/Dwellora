import { useEffect, useMemo, useState } from 'react';
import { api, ApiError } from './lib/api';

type Listing = {
  id:number; headline:string; description?:string; property_title?:string;
  offer_type?:'rent'|'sale'|'short_stay'; price?:string|number; currency?:string;
  billing_period?:string; available_from?:string|null; availability_freshness?:string;
  lister_license_summary?:{status?:string;license_type?:string;number_masked?:string};
};
type ResourceAvailability = {resource_id:number;name:string;code:string;resource_kind:string;capacity:number;available_quantity:number;available:boolean;quoted_total:string|null;quote_error?:unknown};
type Accommodation = {accommodation_type_id:number;name:string;pricing_unit:string;base_price:string;currency:string;resources:ResourceAvailability[]};
type Availability = {listing_id:number;start_date:string;end_date:string;quantity:number;accommodation_types:Accommodation[]};

function msg(error:unknown){return error instanceof ApiError?error.message:error instanceof Error?error.message:'Could not load listings.'}
function tomorrow(){const d=new Date();d.setDate(d.getDate()+1);return d.toISOString().slice(0,10)}
function addDays(date:string,n:number){const d=new Date(date+'T12:00:00');d.setDate(d.getDate()+n);return d.toISOString().slice(0,10)}
function money(value:number|string|undefined,currency='GHS'){if(value==null)return 'Price not provided';return new Intl.NumberFormat('en-GH',{style:'currency',currency,maximumFractionDigits:2}).format(Number(value))}
function period(value?:string){return value==='night'?'per night':value==='month'?'per month':value==='year'?'per year':value==='total'?'total price':''}

export default function Explore({onSignIn}:{onSignIn:()=>void}){
 const [listings,setListings]=useState<Listing[]>([]);
 const [loading,setLoading]=useState(true);
 const [error,setError]=useState('');
 const [search,setSearch]=useState('');
 const [offer,setOffer]=useState('all');
 const [start,setStart]=useState(tomorrow());
 const [end,setEnd]=useState(addDays(tomorrow(),2));
 const [availability,setAvailability]=useState<Record<number,Availability>>({});
 const [checking,setChecking]=useState<number|null>(null);
 const [availabilityError,setAvailabilityError]=useState<Record<number,string>>({});
 const [expanded,setExpanded]=useState<number|null>(null);
 useEffect(()=>{api.get<Listing[]>('/property/listings/').then(setListings).catch(e=>setError(msg(e))).finally(()=>setLoading(false));},[]);
 const visible=useMemo(()=>listings.filter(l=>(offer==='all'||l.offer_type===offer)&&((l.headline+' '+l.property_title+' '+l.description).toLowerCase().includes(search.toLowerCase()))),[listings,offer,search]);
 async function check(l:Listing){
   if(!start||!end||end<=start){setAvailabilityError(a=>({...a,[l.id]:'Choose a valid check-out date after check-in.'}));return;}
   setChecking(l.id);setExpanded(l.id);setAvailabilityError(a=>({...a,[l.id]:''}));
   try{const data=await api.get<Availability>(`/booking/listings/${l.id}/availability/?start_date=${start}&end_date=${end}&quantity=1`);setAvailability(a=>({...a,[l.id]:data}));}
   catch(e){setAvailabilityError(a=>({...a,[l.id]:msg(e)}));}
   finally{setChecking(null);}
 }
 return <div className="explore-page">
   <div className="explore-top"><div className="explore-brand"><span>DW</span><strong>Dwellora</strong></div><button className="explore-login" onClick={onSignIn}>Sign in <span>↗</span></button></div>
   <section className="explore-hero"><div className="hero-copy"><p className="eyebrow">Stay. Settle. Discover.</p><h1>Find a place<br/><em>that fits your life.</em></h1><p>Discover verified accommodation listings with transparent costs and date-aware availability.</p></div><div className="hero-stamp"><span>GHANA</span><strong>01 / 16</strong><small>Regions, one place to begin.</small></div></section>
   <section className="explore-search"><div className="search-field"><label>Search</label><input placeholder="City, property or keyword" value={search} onChange={e=>setSearch(e.target.value)}/></div><div className="search-field"><label>Stay type</label><select value={offer} onChange={e=>setOffer(e.target.value)}><option value="all">All accommodation</option><option value="short_stay">Short stays</option><option value="rent">Long-term rental</option><option value="sale">Properties for sale</option></select></div><div className="search-field"><label>Check-in</label><input type="date" value={start} min={tomorrow()} onChange={e=>{setStart(e.target.value);if(end<=e.target.value)setEnd(addDays(e.target.value,1));setAvailability({});}}/></div><div className="search-field"><label>Check-out</label><input type="date" value={end} min={addDays(start,1)} onChange={e=>{setEnd(e.target.value);setAvailability({});}}/></div></section>
   <section className="explore-results"><div className="results-heading"><div><p className="eyebrow">Public listings</p><h2>Places to explore <span>{loading?'':visible.length}</span></h2></div><div className="results-note">Listings with recent availability confirmation</div></div>
   {loading?<div className="listing-skeleton">Finding places…</div>:error?<div className="explore-error">{error}</div>:visible.length===0?<div className="explore-empty"><strong>No matches found.</strong><p>Try another keyword or accommodation type.</p></div>:<div className="listing-grid">{visible.map((l,index)=><article className="stay-card" key={l.id}><div className="stay-art"><div className="stay-art-grid"/><span className="stay-number">DW / {String(index+1).padStart(2,'0')}</span><span className="stay-type">{l.offer_type?.replace('_',' ')||'Accommodation'}</span><div className="art-monogram">{(l.property_title||l.headline||'D').slice(0,1).toUpperCase()}</div><span className="art-line"/></div><div className="stay-content"><div className="stay-labels"><span>{l.availability_freshness==='fresh'?'Availability confirmed':'Listing'}</span>{l.lister_license_summary?.status==='verified'&&<span className="verified">● Verified provider</span>}</div><h3>{l.headline||l.property_title||'Accommodation listing'}</h3><p className="stay-location">{l.property_title||'Ghana'} <span>·</span> {l.offer_type?.replace('_',' ')}</p><p className="stay-description">{l.description||'Details available from the listing provider.'}</p><div className="stay-price"><strong>{money(l.price,l.currency||'GHS')}</strong><small>{period(l.billing_period)}</small></div><button className="check-availability" onClick={()=>check(l)} disabled={checking!==null}>{checking===l.id?'Checking dates…':expanded===l.id?'Refresh availability':'Check availability'}<span>→</span></button>
     {availabilityError[l.id]&&<p className="availability-error">{availabilityError[l.id]}</p>}
     {expanded===l.id&&availability[l.id]&&<div className="availability-panel"><div className="availability-head"><strong>Available options</strong><small>{start} → {end}</small></div>{availability[l.id].accommodation_types.length===0?<p className="muted">No bookable inventory has been configured for this listing.</p>:availability[l.id].accommodation_types.map(t=><div className="availability-type" key={t.accommodation_type_id}><div><strong>{t.name}</strong><small>{money(t.base_price,t.currency)} / {t.pricing_unit}</small></div>{t.resources.map(r=><div className="resource-row" key={r.resource_id}><span>{r.name||r.code}</span><span>{r.available?(` ${r.available_quantity} available`):'Unavailable'}</span>{r.available&&r.quoted_total&&<strong>{money(r.quoted_total,t.currency)}</strong>}</div>)}</div>)}<button className="reserve-cta" onClick={onSignIn}>Sign in to reserve <span>→</span></button></div>}
   </div></article>)}</div>}
   </section><footer className="explore-footer"><span>DWELLORA</span><p>Better information. Better property decisions.</p><small>Ghana · Built around transparency</small></footer>
 </div>
}
