library(fastRhockey)
library(jsonlite)
prior <- fromJSON("data/audit/xg60-recheck-20261217.json")
ids <- prior$games$id
stopifnot(length(ids)==27, !anyDuplicated(ids))
pbp <- load_nhl_pbp_lite(seasons=2027)
stopifnot(all(c("game_id","period","event_type","event_team_abbr","xg") %in% names(pbp)))
out <- lapply(ids,function(g) {
  d <- pbp[pbp$game_id==g & pbp$period %in% 1:3 & pbp$event_type %in% c("SHOT","MISSED_SHOT","GOAL"),]
  teams <- unique(d$event_team_abbr)
  list(id=g,attempts=nrow(d),missing_xg=sum(!is.finite(d$xg)),invalid_xg=sum(is.finite(d$xg)&(d$xg<0|d$xg>1)),teams=lapply(teams,function(t) {
    a <- d[d$event_team_abbr==t,]
    list(team=t,goals=sum(a$event_type=="GOAL"),sog=sum(a$event_type %in% c("SHOT","GOAL")),attempts=nrow(a),xg=if(all(is.finite(a$xg))) sum(a$xg) else NULL)
  }))
})
report <- list(version=as.character(packageVersion("fastRhockey")),season=2027,games=out)
write_json(report,"fastrhockey-audit.json",auto_unbox=TRUE,pretty=TRUE)
cat(toJSON(report,auto_unbox=TRUE), "\n")
