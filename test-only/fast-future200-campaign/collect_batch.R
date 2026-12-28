# One sequential batch, TEST_ONLY. A failure is an immediate stop, not another target.
library(fastRhockey);library(jsonlite);library(httr2);library(digest)
stopifnot(Sys.getenv("GITHUB_REF")=="refs/heads/test-only/xg-replay59-20261225",
 Sys.getenv("GITHUB_RUN_ATTEMPT")=="1",as.character(packageVersion("fastRhockey"))=="1.0.0",as.character(getRversion())=="4.6.2")
args<-commandArgs(TRUE);stopifnot(length(args)==3L)
batch<-as.integer(args[[1]]);root<-args[[2]];dircode<-args[[3]]
stopifnot(batch>=1L,batch<=19L)
manifest<-fromJSON("campaign-expanded.json",simplifyVector=FALSE)
stopifnot(identical(manifest$scope,"TEST_ONLY_SOURCE_SNAPSHOT_CAMPAIGN"),identical(manifest$production_approved,FALSE),length(manifest$batches[[batch]])<=25)
gate<-fromJSON("route-receipt.json")
stopifnot(gate$original_gate=="PASS",gate$route=="ORIGINAL_SOURCE19_TEST_ONLY",identical(gate$production_approved,FALSE))
dir.create(root,showWarnings=FALSE,recursive=TRUE)
stamp<-function()format(Sys.time(),"%Y-%m-%dT%H:%M:%OS6Z",tz="UTC")
h<-function(p)digest(file=p,algo="sha256")
writej<-function(x,p){stopifnot(!file.exists(p));write_json(x,p,auto_unbox=TRUE,na="null",null="null",digits=NA)}
header<-function(r,n){v<-resp_header(r,n);if(is.null(v)||length(v)==0L)return(NA_character_);stopifnot(is.character(v),length(v)==1L);v}
store_response<-function(r,url,start,dr,label){
  path<-file.path(dr,paste0(label,".json"));stopifnot(!file.exists(path))
  b<-resp_body_raw(r);t<-stamp();writeBin(b,path)
  rec<-list(url=url,response_url=as.character(r$url),status=resp_status(r),started_at=start,fetched_at=t,http_date=header(r,"date"),http_age=header(r,"age"),bytes=length(b),sha256=h(path))
  writej(rec,file.path(dr,paste0(label,"-http.json")))
  stopifnot(resp_status(r)==200L,length(b)>0L)
  list(data=fromJSON(rawToChar(b),simplifyVector=FALSE),receipt=rec)
}
url_pbp<-function(g)sprintf("https://api-web.nhle.com/v1/gamecenter/%s/play-by-play",g)
url_shift<-function(g)paste0("https://api.nhle.com/stats/rest/en/shiftcharts?cayenneExp=gameId=",g)
fetch<-function(g,dr,label){
  url<-url_pbp(g);Sys.sleep(0.75);start<-stamp()
  r<-request(url)|>req_headers("Cache-Control"="no-cache","User-Agent"="FastFuture200-ResearchAudit/2")|>req_timeout(45)|>req_error(is_error=function(resp)FALSE)|>req_perform()
  store_response(r,url,start,dr,label)
}
ns<-asNamespace("fastRhockey");orig<-get(".retry_request",ns)
# Bound and archive the exact responses consumed by the installed original functions.
unlockBinding(".retry_request",ns)
assign(".retry_request",function(url,params=list(),headers=NULL,timeout=60,proxy=NULL,max_tries=3){
  g<-.GlobalEnv$.audit_g;dr<-.GlobalEnv$.audit_dr
  stopifnot(length(params)==0L,is.null(proxy),is.null(headers),is.character(url),length(url)==1L)
  label<-if(identical(url,url_pbp(g)))"fast-pbp-source" else if(identical(url,url_shift(g)))"fast-shift-source" else stop("unapproved source URL")
  stopifnot(!label %in% .GlobalEnv$.audit_calls)
  .GlobalEnv$.audit_calls<-c(.GlobalEnv$.audit_calls,label)
  Sys.sleep(0.75);start<-stamp()
  r<-orig(url,params=list(),headers=c("Cache-Control"="no-cache","User-Agent"="FastFuture200-ResearchAudit/2"),timeout=45,proxy=NULL,max_tries=1)
  z<-store_response(r,url,start,dr,label)
  if(label=="fast-shift-source")stopifnot(is.list(z$data$data),length(z$data$data)>0L,all(vapply(z$data$data,function(x)identical(as.numeric(x$gameId),as.numeric(g)),logical(1))))
  .GlobalEnv$.audit_receipts[[label]]<-z$receipt
  r
},ns);lockBinding(".retry_request",ns)
# No fallback web/HTML source, even if game shifts fail.
trace(".parse_toi_html",tracer=quote(stop("shift fallback disabled for research snapshot",call.=FALSE)),where=ns,print=FALSE)
capture<-function(pbp){
  cols<-c("eventId","sortOrder","event_idx","event_id","event_type","period","period_type","period_time","event_team_abbr","event_player_1_id","event_goalie_id","secondary_type","x","y","game_id")
  stopifnot(is.data.frame(pbp),all(cols%in%names(pbp)))
  .GlobalEnv$.audit_trace[[length(.GlobalEnv$.audit_trace)+1L]]<-pbp[,cols,drop=FALSE]
}
assign(".audit_capture_fn",capture,.GlobalEnv)
trace(".finalize_columns",tracer=quote(.GlobalEnv$.audit_capture_fn(pbp)),where=ns,print=FALSE)
one<-function(f,dr){
  g<-f$id;stopifnot(!dir.exists(dr));dir.create(dr)
  writej(f,file.path(dr,"target.json"))
  .GlobalEnv$.audit_g<-g;.GlobalEnv$.audit_dr<-dr;.GlobalEnv$.audit_calls<-character();.GlobalEnv$.audit_receipts<-list();.GlobalEnv$.audit_trace<-list()
  b1<-fetch(g,dr,"official-before")
  stopifnot(b1$data$id==g,b1$data$gameState=="OFF",b1$data$gameType==2,b1$data$homeTeam$abbrev==f$home,b1$data$awayTeam$abbrev==f$away,b1$data$startTimeUTC==f$start)
  # Archived official revision triggers stop, not silent replacement.
  stopifnot(b1$receipt$sha256==f$official_receipt$sha256)
  fs<-stamp();d<-nhl_game_pbp(g,include_shifts=TRUE);fe<-stamp()
  stopifnot(identical(.GlobalEnv$.audit_calls,c("fast-pbp-source","fast-shift-source")),length(.GlobalEnv$.audit_receipts)==2L,
    length(.GlobalEnv$.audit_trace)==1L,is.data.frame(d),nrow(d)>0L,any(d$event_type=="CHANGE"))
  writej(d,file.path(dr,"fast-raw.json"));writej(.GlobalEnv$.audit_trace[[1]],file.path(dr,"direct-lineage.json"))
  b2<-fetch(g,dr,"official-after")
  r<-list(receipt_schema="FAST_SOURCE_RECEIPT_V3_DIRECT_TRACE",scope="TEST_ONLY",production_approved=FALSE,id=g,target=f,before=b1$receipt,after=b2$receipt,fast_pbp=.GlobalEnv$.audit_receipts[["fast-pbp-source"]],fast_shift=.GlobalEnv$.audit_receipts[["fast-shift-source"]],fast_started_at=fs,fast_finished_at=fe,fast_raw_sha256=h(file.path(dr,"fast-raw.json")),direct_lineage_sha256=h(file.path(dr,"direct-lineage.json")),run_id=Sys.getenv("GITHUB_RUN_ID"),run_attempt=Sys.getenv("GITHUB_RUN_ATTEMPT"),head_sha=Sys.getenv("GITHUB_SHA"),package_version=as.character(packageVersion("fastRhockey")),first_provider_publication_known=FALSE,published_at=NULL)
  writej(r,file.path(dr,"receipt.json"))
  stopifnot(b1$receipt$sha256==b2$receipt$sha256,b1$receipt$sha256==r$fast_pbp$sha256)
  aa<-d[d$period%in%1:3 & d$event_type%in%c("SHOT","MISSED_SHOT","GOAL"),]
  a<-aa[,c("event_id","period","event_type","event_team_abbr","period_time","event_player_1_id","x","y")]
  names(a)<-c("event_id","period","event_type","team","time","player","x","y")
  q<-d[!d$event_type%in%c("PERIOD_START","DELAYED_PENALTY"),];q$xg<-NULL
  z<-get("helper_nhl_calculate_xg",ns)(q);stopifnot(!anyDuplicated(z$event_id))
  v<-z$xg[match(a$event_id,z$event_id)];old<-is.finite(aa$xg)
  stopifnot(all(is.finite(v)),all(v>=0&v<=1),all(abs(v[old]-aa$xg[old])<=1e-10))
  a$xg_original<-aa$xg;a$xg_recalculated<-v
  writej(a,file.path(dr,"fast-events.json"))
  # Independent verifier publishes an immutable sidecar + per-game status.
  rc<-system2("python",c(shQuote(file.path(dircode,"verify_game.py")),shQuote(dr)))
  stopifnot(rc==0L)
}
results<-list()
for(g in manifest$batches[[batch]]){
  f<-manifest$targets[[as.character(g)]];dr<-file.path(root,as.character(g))
  ok<-tryCatch({one(f,dr);TRUE},error=function(e){if(dir.exists(dr)&&!file.exists(file.path(dr,"error.json")))writej(list(id=g,scope="TEST_ONLY",status="HOLD",reason=conditionMessage(e)),file.path(dr,"error.json"));message("STOP ",g,": ",conditionMessage(e));FALSE})
  results[[length(results)+1L]]<-list(id=g,status=if(ok)"VERIFIED_RESEARCH" else "HOLD")
  writeLines(paste(g,if(ok)"VERIFIED_RESEARCH" else "HOLD"),sep="\n");flush.console()
  if(!ok)break
}
writej(list(scope="TEST_ONLY",production_approved=FALSE,batch=batch,planned=manifest$batches[[batch]],results=results),file.path(root,"batch-attempts.json"))
stopifnot(length(results)==length(manifest$batches[[batch]]),all(vapply(results,function(x)x$status=="VERIFIED_RESEARCH",logical(1))))
