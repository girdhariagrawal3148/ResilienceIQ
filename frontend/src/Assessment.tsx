export type Context={
  activity:string;critical:boolean;remaining:number|null;cause:string;pending:number|null;
  review:boolean;status:string;advice:string;contextSize:number;contextErrors:number;
};

export function Assessment({context:c}:{context?:Context}){
  if(!c)return null;
  const facts=[c.activity && (c.critical?"Critical step · ":"Step · ")+c.activity,
    c.status==="Recovered"?"Recovery reported":c.status==="Exhausted"?"Retries exhausted":"",
    c.cause && "Possible cause · "+c.cause,
    c.remaining!=null && c.remaining+" retries left",c.pending!=null && c.pending+" pending",
    c.contextErrors>0 && c.contextErrors+" unresolved errors in "+c.contextSize+" entries"].filter(Boolean);
  if(!facts.length && !c.advice)return null;
  return <div>
    {c.review && <strong role="alert">Client review required · </strong>}
    {facts.join(" · ")}
    {c.advice && <sub>{c.advice}</sub>}
  </div>
}
