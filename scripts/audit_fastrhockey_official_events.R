library(fastRhockey)
library(jsonlite)
library(httr)
library(digest)
plan <- fromJSON("data/audit/fastrhockey-xg30-plan-20261218.json")
ids <- sort(unique(plan$ids))
stopifnot(length(ids)==494)
part <- as.integer(Sys.getenv("AUDIT_PART","1"))
ids <- ids[ceiling(seq_along(ids)/50)==part]
fetch <- function(g) {
 u <- sprintf("https://api-web.nhle.com/v1/gamecenter/%s/play-by-play",g)
 r <- RETRY("GET",u,times=5,pause_base=5,pause_cap=120,terminate_on=c(400,404))
 stop_for_status(r)
 raw <- content(r,as="raw")
 list(data=fromJSON(rawToChar(raw),simplifyVector=FALSE),sha=digest(raw,algo="sha256",serialize=FALSE))
}
out <- lapply(ids,function(g) {
 tryCatch({
 Sys.sleep(3)
 d <- nhl_game_pbp(g)
 Sys.sleep(3)
 f <- fetch(g); p <- f$data
 stopifnot(as.numeric(p$id)==g,p$gameState=="OFF",p$gameType==2)
 a <- d[d$period %in% 1:3 & d$event_type %in% c("SHOT","MISSED_SHOT","GOAL"),]
 plays <- Filter(function(x) x$periodDescriptor$number %in% 1:3 && x$typeDescKey %in% c("shot-on-goal","missed-shot","goal"),p$plays)
 types <- c("shot-on-goal"="SHOT","missed-shot"="MISSED_SHOT","goal"="GOAL")
 team <- function(x) {if(is.null(x)) return(NA_character_); if(x==p$homeTeam$id) p$homeTeam$abbrev else if(x==p$awayTeam$id) p$awayTeam$abbrev else NA_character_}
 b <- do.call(rbind,lapply(plays,function(x) data.frame(id=x$eventId,period=x$periodDescriptor$number,type=unname(types[x$typeDescKey]),team=team(x$details$eventOwnerTeamId))))
 stopifnot(!anyDuplicated(a$event_id),!anyDuplicated(b$id),!anyNA(b))
 ka <- paste(a$event_id,a$period,a$event_type,a$event_team_abbr,sep="|")
 kb <- paste(b$id,b$period,b$type,b$team,sep="|")
 list(id=g,official_sha256=f$sha,fast_attempts=length(ka),official_attempts=length(kb),fast_only=setdiff(ka,kb),official_only=setdiff(kb,ka),eligible=setequal(ka,kb)&&setequal(b$period,1:3))
 },error=function(e) list(id=g,eligible=FALSE,error=conditionMessage(e)))
})
report <- list(part=part,version=as.character(packageVersion("fastRhockey")),games=out)
write_json(report,"official-events.json",auto_unbox=TRUE,pretty=TRUE)
cat(toJSON(report,auto_unbox=TRUE),"\n")
