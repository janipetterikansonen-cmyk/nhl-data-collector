# TEST_ONLY offline. Raw PBP and either archived JSON or derived shift table are the only inputs.
suppressPackageStartupMessages({library(fastRhockey);library(jsonlite);library(httr2)})
stopifnot(Sys.getenv("GITHUB_REF")=="refs/heads/test-only/xg-replay59-20261225",Sys.getenv("GITHUB_RUN_ATTEMPT")=="1",
 as.character(packageVersion("fastRhockey"))=="1.0.0",as.character(getRversion())=="4.6.2")
args<-commandArgs(TRUE);stopifnot(length(args)==1L)
root<-args[[1]];ns<-asNamespace("fastRhockey")
stopifnot(!dir.exists(file.path(root,"replay")));dir.create(file.path(root,"replay"))
writej<-function(x,path){stopifnot(!file.exists(path));write_json(x,path,auto_unbox=TRUE,na="null",null="null",digits=NA)}
trace(".parse_toi_html",tracer=quote(stop("OFFLINE HTML fallback forbidden",call.=FALSE)),where=ns,print=FALSE)
trace("req_perform",tracer=quote(stop("OFFLINE HTTP request forbidden",call.=FALSE)),where=asNamespace("httr2"),print=FALSE)
if(requireNamespace("httr",quietly=TRUE))trace("GET",tracer=quote(stop("OFFLINE HTTP GET forbidden",call.=FALSE)),where=asNamespace("httr"),print=FALSE)
capture<-function(pbp){
 cols<-c("eventId","sortOrder","event_idx","event_id","event_type","period","period_type","period_time","event_team_abbr","event_player_1_id","event_goalie_id","secondary_type","x","y","game_id")
 stopifnot(is.data.frame(pbp),all(cols%in%names(pbp)))
 .GlobalEnv$.audit_trace[[length(.GlobalEnv$.audit_trace)+1L]]<-pbp[,cols,drop=FALSE]
}
assign(".audit_capture_fn",capture,.GlobalEnv)
trace(".finalize_columns",tracer=quote(.GlobalEnv$.audit_capture_fn(pbp)),where=ns,print=FALSE)
orig<-get(".retry_request",ns)
unlockBinding(".retry_request",ns)
assign(".retry_request",function(url,params=list(),headers=NULL,timeout=60,proxy=NULL,max_tries=3){
 g<-.GlobalEnv$.audit_g;dr<-.GlobalEnv$.audit_dr
 stopifnot(is.character(url),length(url)==1L,length(params)==0L,is.null(proxy),is.null(headers))
 pbp<-sprintf("https://api-web.nhle.com/v1/gamecenter/%s/play-by-play",g)
 shift<-paste0("https://api.nhle.com/stats/rest/en/shiftcharts?cayenneExp=gameId=",g)
 label<-if(identical(url,pbp)) "pbp" else if(identical(url,shift)) "shift" else stop("OFFLINE unknown request",call.=FALSE)
 stopifnot(!label %in% .GlobalEnv$.audit_calls)
 .GlobalEnv$.audit_calls<-c(.GlobalEnv$.audit_calls,label)
 path<-file.path(dr,if(label=="pbp")"pbp.json" else .GlobalEnv$.shift_file)
 b<-readBin(path,"raw",n=file.info(path)$size)
 stopifnot(length(b)>0L)
 # In-memory transport response: never represents a new HTTP provider response.
 structure(list(method="GET",url=url,status_code=200L,headers=structure(list("content-type"="application/json; charset=utf-8"),class="httr2_headers"),body=b),class="httr2_response")
},ns);lockBinding(".retry_request",ns)
run<-function(g,mode){
 .GlobalEnv$.audit_g<-g;.GlobalEnv$.audit_dr<-file.path(root,as.character(g))
 .GlobalEnv$.audit_trace<-list();.GlobalEnv$.audit_calls<-character()
 .GlobalEnv$.shift_file<-if(mode=="archived-json")"fast-shift-source.json" else "derived-shifts.json"
 dr<-file.path(root,"replay",paste0(g,"-",mode));dir.create(dr)
 d<-nhl_game_pbp(g,include_shifts=TRUE)
 stopifnot(identical(.GlobalEnv$.audit_calls,c("pbp","shift")),length(.GlobalEnv$.audit_trace)==1L,is.data.frame(d),nrow(d)>0L,any(d$event_type=="CHANGE"))
 writej(d,file.path(dr,"fast-raw.json"));writej(.GlobalEnv$.audit_trace[[1]],file.path(dr,"direct-lineage.json"))
 aa<-d[d$period%in%1:3 & d$event_type%in%c("SHOT","MISSED_SHOT","GOAL"),]
 a<-aa[,c("event_id","period","event_type","event_team_abbr","period_time","event_player_1_id","x","y")]
 names(a)<-c("event_id","period","event_type","team","time","player","x","y")
 q<-d[d$period%in%1:3 & !d$event_type%in%c("PERIOD_START","DELAYED_PENALTY"),];q$xg<-NULL
 stopifnot(all(q$period%in%1:3))
 features<-get("helper_nhl_prepare_xg_data",ns)(q)
 z<-get("helper_nhl_calculate_xg",ns)(q)
 stopifnot(!anyDuplicated(z$event_id),!anyDuplicated(a$event_id),!anyDuplicated(features$event_id),setequal(features$event_id,a$event_id),all(a$event_id%in%z$event_id),all(z$event_id%in%q$event_id))
 v<-z$xg[match(a$event_id,z$event_id)];old<-is.finite(aa$xg)
 stopifnot(length(v)==nrow(a),all(is.finite(v)),all(v>=0&v<=1),all(abs(v[old]-aa$xg[old])<=1e-10))
 a$xg_original<-aa$xg;a$xg_recalculated<-v
 writej(a,file.path(dr,"fast-events.json"));writej(features,file.path(dr,"features.json"))
 list(id=g,mode=mode,status="REPLAY_COMPLETE",events=nrow(a),rows=nrow(d),change_rows=sum(d$event_type=="CHANGE"),feature_rows=nrow(features),regulation_only_recalculation=TRUE,offline_inputs=.GlobalEnv$.audit_calls)
}
results<-list()
for(g in c(2026020094L,2026020112L))for(mode in c("archived-json","html-derived")){
 if(!file.exists(file.path(root,as.character(g),"derived-shifts.json"))){results[[length(results)+1L]]<-list(id=g,mode=mode,status="HOLD",error="structural control unavailable");next}
 r<-tryCatch(run(g,mode),error=function(e)list(id=g,mode=mode,status="HOLD",error=conditionMessage(e)))
 results[[length(results)+1L]]<-r;print(r)
}
unlockBinding(".retry_request",ns);assign(".retry_request",orig,ns);lockBinding(".retry_request",ns)
writej(list(scope="TEST_ONLY_OFFLINE_CONTROL_REPLAY",production_approved=FALSE,nhl_calls=0L,real_locks=0L,odds_papi_credits=0L,results=results),file.path(root,"replay-summary.json"))
stopifnot(all(vapply(results,function(r)r$status=="REPLAY_COMPLETE",logical(1))))
