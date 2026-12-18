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
g <- ids[1]
d <- nhl_game_pbp(g)
f <- fetch(g)
a <- d[d$period %in% 1:3 & d$event_type %in% c("SHOT","MISSED_SHOT","GOAL"),]
p <- Filter(function(x) x$typeDescKey %in% c("shot-on-goal","missed-shot","goal"),f$data$plays)
report <- list(columns=names(a),fast=head(a,3),official=head(p,3))
write_json(report,"official-event-schema.json",auto_unbox=TRUE,na="null",pretty=TRUE)
cat(toJSON(report,auto_unbox=TRUE,na="null"),"\n")
