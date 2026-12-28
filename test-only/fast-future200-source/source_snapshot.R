library(fastRhockey);library(jsonlite);library(httr2);library(digest)
stopifnot(as.character(packageVersion("fastRhockey"))=="1.0.0",Sys.getenv("GITHUB_REF")=="refs/heads/test-only/xg-replay59-20261225")
root <- "source-snapshot-evidence";dir.create(root,showWarnings=FALSE)
targets <- fromJSON("test-only/fast-future200-source/targets.json",simplifyVector=FALSE)
stopifnot(identical(targets$scope,"TEST_ONLY"),identical(targets$production_approved,FALSE),length(targets$fixtures)==19)
stamp <- function() format(Sys.time(), "%Y-%m-%dT%H:%M:%OS6Z", tz="UTC")
h <- function(path) digest(file=path,algo="sha256")
header_scalar <- function(r,name) {
 v <- resp_header(r,name)
 if(is.null(v)||length(v)==0L) return(NA_character_)
 stopifnot(is.character(v),length(v)==1L)
 v
}
fetch <- function(g,dir,label) {
 url <- sprintf("https://api-web.nhle.com/v1/gamecenter/%s/play-by-play",g)
 started <- stamp()
 r <- request(url) |> req_headers("Cache-Control"="no-cache","User-Agent"="FastFuture200-ResearchAudit/1") |> req_timeout(45) |> req_retry(max_tries=2) |> req_perform()
 b <- resp_body_raw(r);t <- stamp(); path <- file.path(dir,paste0(label,".json"));writeBin(b,path)
 list(data=fromJSON(rawToChar(b),simplifyVector=FALSE),receipt=list(url=url,status=resp_status(r),started_at=started,fetched_at=t,http_date=header_scalar(r,"date"),http_age=header_scalar(r,"age"),bytes=length(b),sha256=h(path)))
}
value <- function(x) if(is.null(x)) NA else x
official <- function(p,f){
 stopifnot(as.numeric(p$id)==f$id,p$gameState=="OFF",p$gameType==2,p$homeTeam$abbrev==f$home,p$awayTeam$abbrev==f$away,p$startTimeUTC==f$start)
 plays <- Filter(function(x) x$periodDescriptor$number %in% 1:3 && x$periodDescriptor$periodType=="REG" && x$typeDescKey %in% c("shot-on-goal","missed-shot","goal"),p$plays)
 types <- c("shot-on-goal"="SHOT","missed-shot"="MISSED_SHOT","goal"="GOAL")
 team <- function(x) {if(is.null(x)) return(NA_character_);if(x==p$homeTeam$id)p$homeTeam$abbrev else if(x==p$awayTeam$id)p$awayTeam$abbrev else NA_character_}
 do.call(rbind,lapply(plays,function(x) data.frame(event_id=x$eventId,period=x$periodDescriptor$number,event_type=unname(types[x$typeDescKey]),team=team(x$details$eventOwnerTeamId),time=x$timeInPeriod,player=value(if(x$typeDescKey=="goal")x$details$scoringPlayerId else x$details$shootingPlayerId),x=value(x$details$xCoord),y=value(x$details$yCoord))))
}
keys<-function(x)do.call(paste,c(x[,c("period","event_type","team","time","player","x","y")],sep="|"))
one <- function(f){
 g <- f$id;dr <- file.path(root,as.character(g));dir.create(dr)
 b1 <- fetch(g,dr,"official-before");Sys.sleep(1)
 fast_start<-stamp(); d<-nhl_game_pbp(g); fast_end<-stamp(); write_json(d,file.path(dr,"fast-raw.json"),auto_unbox=TRUE,na="null",digits=NA);Sys.sleep(1)
 b2<-fetch(g,dr,"official-after")
 receipt<-list(receipt_schema="FAST_SOURCE_RECEIPT_V2",scope="TEST_ONLY",id=g,target=f,before=b1$receipt,after=b2$receipt,fast_started_at=fast_start,fast_finished_at=fast_end,fast_raw_sha256=h(file.path(dr,"fast-raw.json")),run_id=Sys.getenv("GITHUB_RUN_ID"),run_attempt=Sys.getenv("GITHUB_RUN_ATTEMPT"),head_sha=Sys.getenv("GITHUB_SHA"),package_version=as.character(packageVersion("fastRhockey")),production_approved=FALSE)
 write_json(receipt,file.path(dr,"receipt.json"),auto_unbox=TRUE,pretty=TRUE,na="null",null="null")
 aa<-d[d$period %in% 1:3 & d$event_type %in% c("SHOT","MISSED_SHOT","GOAL"),]
 a<-aa[,c("event_id","period","event_type","event_team_abbr","period_time","event_player_1_id","x","y")]
 names(a)<-c("event_id","period","event_type","team","time","player","x","y")
 o1<-official(b1$data,f);o2<-official(b2$data,f)
 k<-keys(a);k1<-keys(o1);k2<-keys(o2)
 stable<-!anyNA(o1)&&!anyNA(o2)&&!anyDuplicated(o1$event_id)&&!anyDuplicated(o2$event_id)&&identical(sort(paste(o1$event_id,k1)),sort(paste(o2$event_id,k2)))&&identical(b1$receipt$sha256,b2$receipt$sha256)
 # If fastRhockey uses different event IDs, require the full identity key to be
 # unique on both sides. A collision can only be resolved by exact ID + key match.
 id_exact<-identical(sort(paste(a$event_id,k)),sort(paste(o2$event_id,k2)))
 unique_keys<-!anyDuplicated(k)&&!anyDuplicated(k2)
 exact<-stable&&!anyNA(a)&&!anyDuplicated(a$event_id)&&identical(sort(k),sort(k2))&&(unique_keys||id_exact)&&setequal(o2$period,1:3)
 q<-d[!d$event_type %in% c("PERIOD_START","DELAYED_PENALTY"),];q$xg<-NULL
 calc<-get("helper_nhl_calculate_xg",asNamespace("fastRhockey"));z<-calc(q)
 stopifnot(!anyDuplicated(z$event_id));v<-z$xg[match(a$event_id,z$event_id)]
 old<-is.finite(aa$xg);ok<-all(is.finite(v))&&all(v>=0&v<=1)&&all(abs(v[old]-aa$xg[old])<=1e-10)
 a$xg_original<-aa$xg;a$xg_recalculated<-v
 write_json(a,file.path(dr,"fast-events.json"),auto_unbox=TRUE,na="null",digits=NA)
 write_json(o2,file.path(dr,"official-events.json"),auto_unbox=TRUE,na="null")
 ts<-lapply(sort(c(f$home,f$away)),function(t){i<-a$team==t;j<-o2$team==t;list(team=t,fast_attempts=sum(i),official_attempts=sum(j),fast_goals=sum(a$event_type[i]=="GOAL"),official_goals=sum(o2$event_type[j]=="GOAL"),fast_xg=sum(v[i]))})
 rep<-list(id=g,scope="TEST_ONLY",official_stable=stable,unique_keys=unique_keys,exact_id_and_key=id_exact,exact_event_match=exact,xg_ok=ok,recovered=sum(!old),teams=ts,eligible_event_identity=exact&&ok,official_raw_differs_from_archive=b2$receipt$sha256!=f$official_receipt$sha256,production_approved=FALSE)
 write_json(rep,file.path(dr,"report.json"),auto_unbox=TRUE,pretty=TRUE,digits=NA,na="null")
 rep
}
out<-list()
for(f in targets$fixtures){
 resp<-tryCatch(one(f),error=function(e)list(id=f$id,scope="TEST_ONLY",error=conditionMessage(e),eligible_event_identity=FALSE,production_approved=FALSE))
 out[[length(out)+1]]<-resp
 print(resp[c("id","eligible_event_identity","error")])
 Sys.sleep(1)
}
write_json(list(scope="TEST_ONLY",target_sha256=h("test-only/fast-future200-source/targets.json"),started_run_id=Sys.getenv("GITHUB_RUN_ID"),finished_at=stamp(),results=out,production_approved=FALSE),file.path(root,"summary.json"),auto_unbox=TRUE,pretty=TRUE,na="null",digits=NA)
