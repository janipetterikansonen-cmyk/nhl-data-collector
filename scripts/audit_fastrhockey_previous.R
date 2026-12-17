library(fastRhockey)
library(jsonlite)
library(dplyr)
ids <- fromJSON("data/audit/fastrhockey-direct-xgb-20261217.json")$games$id
allowed <- c("FACEOFF","GIVEAWAY","TAKEAWAY","BLOCKED_SHOT","HIT","MISSED_SHOT","SHOT","STOP","PENALTY","GOAL")
out <- lapply(ids,function(g){
 d <- nhl_game_pbp(g)
 p <- d %>% filter(period_type!="SHOOTOUT",is.na(secondary_type)|!tolower(secondary_type)%in%c("penalty shot"),event_type!="CHANGE") %>% group_by(game_id,period) %>% mutate(previous=lag(event_type),previous_id=lag(event_id),previous_time=lag(period_time)) %>% ungroup()
 m <- p %>% filter(period %in% 1:3,event_type %in% c("SHOT","MISSED_SHOT","GOAL"),!is.finite(xg)) %>% mutate(excluded_by_filter=!(previous %in% allowed)) %>% select(event_id,event_type,period,period_time,previous,previous_id,previous_time,excluded_by_filter)
 list(id=g,events=as.data.frame(m))
})
report <- list(version=as.character(packageVersion("fastRhockey")),games=out)
write_json(report,"fastrhockey-previous.json",auto_unbox=TRUE,na="null",pretty=TRUE)
cat(toJSON(report,auto_unbox=TRUE,na="null"),"\n")
