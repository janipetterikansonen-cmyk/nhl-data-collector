library(fastRhockey); library(jsonlite); library(httr2); library(digest)
stopifnot(as.character(packageVersion("fastRhockey"))=="1.0.0")
dir.create("fast-recheck-evidence",showWarnings=FALSE)
root <- "fast-recheck-evidence"; g <- 2026020586
url <- sprintf("https://api-web.nhle.com/v1/gamecenter/%s/play-by-play",g)
stamp <- function() format(Sys.time(), "%Y-%m-%dT%H:%M:%OS6Z", tz="UTC")
fetch <- function(label) {
 r <- request(url) |> req_retry(max_tries=2) |> req_timeout(90) |> req_perform()
 raw <- resp_body_raw(r); t <- stamp()
 writeBin(raw, file.path(root,paste0(label,".json")))
 list(data=fromJSON(rawToChar(raw),simplifyVector=FALSE),receipt=list(url=url, fetched_at=t, bytes=length(raw), sha256=digest(raw,algo="sha256",serialize=FALSE)))
}
val <- function(x) if(is.null(x)) NA else x
official <- function(p){
 stopifnot(as.numeric(p$id)==g,p$gameState=="OFF",p$gameType==2,p$homeTeam$abbrev=="FLA",p$awayTeam$abbrev=="STL")
 plays <- Filter(function(x) x$periodDescriptor$number %in% 1:3 && x$periodDescriptor$periodType=="REG" && x$typeDescKey %in% c("shot-on-goal","missed-shot","goal"),p$plays)
 types <- c("shot-on-goal"="SHOT","missed-shot"="MISSED_SHOT","goal"="GOAL")
 team <- function(x) {if(is.null(x)) return(NA_character_); if(x==p$homeTeam$id) p$homeTeam$abbrev else if(x==p$awayTeam$id) p$awayTeam$abbrev else NA_character_}
 do.call(rbind,lapply(plays,function(x) data.frame(event_id=x$eventId,period=x$periodDescriptor$number,event_type=unname(types[x$typeDescKey]),team=team(x$details$eventOwnerTeamId),time=x$timeInPeriod,player=val(if(x$typeDescKey=="goal") x$details$scoringPlayerId else x$details$shootingPlayerId),x=val(x$details$xCoord),y=val(x$details$yCoord))))
}
keys <- function(x) do.call(paste,c(x[,c("period","event_type","team","time","player","x","y")],sep="|"))
b1 <- fetch("official-before"); Sys.sleep(3)
fast_start <- stamp(); d <- nhl_game_pbp(g); fast_end <- stamp(); Sys.sleep(3)
# Retain the complete fast event table before xG recalculation, not just aggregates.
write_json(d,file.path(root,"fast-raw.json"),auto_unbox=TRUE,na="null",digits=NA)
b2 <- fetch("official-after")
write_json(list(before=b1$receipt,after=b2$receipt,fast_started_at=fast_start,fast_finished_at=fast_end,run_id=Sys.getenv("GITHUB_RUN_ID"),run_attempt=Sys.getenv("GITHUB_RUN_ATTEMPT"),head_sha=Sys.getenv("GITHUB_SHA"),production_approved=FALSE),file.path(root,"receipt.json"),auto_unbox=TRUE,pretty=TRUE)
a <- d[d$period %in% 1:3 & d$event_type %in% c("SHOT","MISSED_SHOT","GOAL"),]
aa <- a[,c("event_id","period","event_type","event_team_abbr","period_time","event_player_1_id","x","y")]
names(aa) <- c("event_id","period","event_type","team","time","player","x","y")
bb1 <- official(b1$data);bb2 <- official(b2$data)
ka <- keys(aa); k1 <- keys(bb1); k2 <- keys(bb2)
stable <- !anyNA(bb1)&&!anyNA(bb2)&&!anyDuplicated(bb1$event_id)&&!anyDuplicated(bb2$event_id)&&identical(sort(paste(bb1$event_id,k1)),sort(paste(bb2$event_id,k2)))
exact_match <- stable&&!anyNA(aa)&&!anyDuplicated(aa$event_id)&&!anyDuplicated(ka)&&!anyDuplicated(k2)&&identical(sort(ka),sort(k2))&&setequal(bb2$period,1:3)
# Require exact event multisets, no nearest-neighbor tolerance.
q <- d[!d$event_type %in% c("PERIOD_START","DELAYED_PENALTY"),]; q$xg <- NULL
calc <- get("helper_nhl_calculate_xg",asNamespace("fastRhockey")); z <- calc(q)
stopifnot(!anyDuplicated(z$event_id)); v <- z$xg[match(a$event_id,z$event_id)]
old <- is.finite(a$xg); xg_ok <- all(is.finite(v))&&all(v>=0 & v<=1)&&all(abs(v[old]-a$xg[old])<=1e-10)
aa$xg_original <- a$xg;aa$xg_recalculated <- v
write_json(aa,file.path(root,"fast-events.json"),auto_unbox=TRUE,na="null",digits=NA)
write_json(bb1,file.path(root,"official-before-events.json"),auto_unbox=TRUE,na="null")
write_json(bb2,file.path(root,"official-after-events.json"),auto_unbox=TRUE,na="null")
teams <- lapply(sort(unique(aa$team)),function(t){i<-aa$team==t;j<-bb2$team==t;list(team=t,fast_attempts=sum(i),official_attempts=sum(j),fast_goals=sum(aa$event_type[i]=="GOAL"),official_goals=sum(bb2$event_type[j]=="GOAL"),fast_xg=sum(v[i]))})
report <- list(scope="RESEARCH_ONLY",id=g,version=as.character(packageVersion("fastRhockey")),official_stable=stable,exact_event_match=exact_match,xg_ok=xg_ok,recovered=sum(!old),fast_only=setdiff(ka,k2),official_only=setdiff(k2,ka),teams=teams,eligible=exact_match&&xg_ok,production_approved=FALSE)
write_json(report,file.path(root,"report.json"),auto_unbox=TRUE,pretty=TRUE,digits=NA)
print(report)
stopifnot(report$eligible)
