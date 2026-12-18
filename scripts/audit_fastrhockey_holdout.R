library(fastRhockey)
library(jsonlite)
pilot <- fromJSON("data/audit/fastrhockey-direct-xgb-20261217.json")$games$id
ids <- setdiff(2026020154:2026020253,pilot)
stopifnot(length(ids)==100)
ns <- asNamespace("fastRhockey")
calc <- get("helper_nhl_calculate_xg",ns)
out <- lapply(ids,function(g){
 Sys.sleep(2)
 d <- nhl_game_pbp(g)
 a <- d[d$period %in% 1:3 & d$event_type %in% c("SHOT","MISSED_SHOT","GOAL"),]
 stopifnot(!anyDuplicated(a$event_id))
 # Diagnostic only: remove metadata markers, never actual shots.
 q <- d[!d$event_type %in% c("PERIOD_START","DELAYED_PENALTY"),]
 q$xg <- NULL
 b <- calc(q)
 stopifnot(!anyDuplicated(b$event_id))
 v <- b$xg[match(a$event_id,b$event_id)]
 old <- is.finite(a$xg)
 recovered <- !old & is.finite(v) & v>=0 & v<=1
 list(id=g,attempts=nrow(a),missing=sum(!old),recovered=sum(recovered),old_changed=sum(old & (!is.finite(v)|abs(v-a$xg)>1e-10)),remaining=sum(!old & !recovered),events=data.frame(event_id=a$event_id[!old],candidate_xg=v[!old]))
})
report <- list(version=as.character(packageVersion("fastRhockey")),method="diagnostic metadata exclusion only; no production approval",games=out)
write_json(report,"fastrhockey-holdout.json",auto_unbox=TRUE,na="null",pretty=TRUE)
cat(toJSON(report,auto_unbox=TRUE,na="null"),"\n")
