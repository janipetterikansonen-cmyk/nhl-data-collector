library(fastRhockey)
library(jsonlite)
ids <- fromJSON("data/audit/xg60-recheck-20261217.json")$games$id
stopifnot(length(ids)==27,!anyDuplicated(ids))
fn <- getExportedValue("fastRhockey","nhl_game_pbp")
print(formals(fn))
out <- lapply(ids,function(g) {
  tryCatch({
    d <- fn(g)
    cols <- names(d)
    if(!all(c("period","event_type","event_team_abbr","xg") %in% cols)) return(list(id=g,status="schema_mismatch",columns=cols,rows=nrow(d)))
    d <- d[d$period %in% 1:3 & d$event_type %in% c("SHOT","MISSED_SHOT","GOAL"),]
    list(id=g,status="retrieved",attempts=nrow(d),missing_xg=sum(!is.finite(d$xg)),invalid_xg=sum(is.finite(d$xg)&(d$xg<0|d$xg>1)),teams=lapply(unique(d$event_team_abbr),function(t){
      a <- d[d$event_team_abbr==t,]
      list(team=t,goals=sum(a$event_type=="GOAL"),sog=sum(a$event_type %in% c("SHOT","GOAL")),attempts=nrow(a),xg=if(nrow(a)>0 && all(is.finite(a$xg))) sum(a$xg) else NULL)
    }))
  },error=function(e) list(id=g,status="error",message=conditionMessage(e)))
})
report <- list(version=as.character(packageVersion("fastRhockey")),games=out)
write_json(report,"fastrhockey-direct.json",auto_unbox=TRUE,pretty=TRUE)
cat(toJSON(report,auto_unbox=TRUE),"\n")
