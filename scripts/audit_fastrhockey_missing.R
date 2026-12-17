library(fastRhockey)
library(jsonlite)
ids <- fromJSON("data/audit/fastrhockey-direct-xgb-20261217.json")$games$id
fields <- c("game_id","event_id","event_type","secondary_type","event_team_abbr","period","period_time","x","y","x_fixed","y_fixed","shot_distance","shot_angle","empty_net","strength_state","event_goalie_id","event_player_1_id","reason","secondaryReason")
out <- lapply(ids,function(g){
 d <- nhl_game_pbp(g)
 d <- d[d$period %in% 1:3 & d$event_type %in% c("SHOT","MISSED_SHOT","GOAL"),]
 m <- d[!is.finite(d$xg),intersect(fields,names(d)),drop=FALSE]
 list(id=g,attempts=nrow(d),missing=nrow(m),events=m)
})
report <- list(version=as.character(packageVersion("fastRhockey")),xgboost=as.character(packageVersion("xgboost")),games=out)
write_json(report,"fastrhockey-missing.json",auto_unbox=TRUE,na="null",pretty=TRUE)
cat(toJSON(report,auto_unbox=TRUE,na="null"),"\n")
