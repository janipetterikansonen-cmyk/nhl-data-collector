library(fastRhockey);library(jsonlite)
stopifnot(as.character(packageVersion("fastRhockey"))=="1.0.0")
root <- "frozen-input"
ref <- fromJSON(file.path(root,"fast-events.json"))
d <- fromJSON(file.path(root,"fast-raw.json"))
stopifnot(nrow(d)>0,all(d$game_id==2026020586),length(unique(d$home_abbr))==1,unique(d$home_abbr)=="FLA",unique(d$away_abbr)=="STL")
a <- d[d$period %in% 1:3 & d$event_type %in% c("SHOT","MISSED_SHOT","GOAL"),]
stopifnot(nrow(a)==103,!anyDuplicated(a$event_id),setequal(a$event_id,ref$event_id))
q <- d[!d$event_type %in% c("PERIOD_START","DELAYED_PENALTY"),];q$xg<-NULL
z <- get("helper_nhl_calculate_xg",asNamespace("fastRhockey"))(q)
stopifnot(!anyDuplicated(z$event_id))
v <- z$xg[match(ref$event_id,z$event_id)]
expected <- ref$xg_recalculated
stopifnot(length(v)==103,all(is.finite(v)),all(v>=0&v<=1),all(abs(v-expected)<=1e-10))
rep<-list(scope="TEST_ONLY_FROZEN_INPUT_ONLY",production_approved=FALSE,live_source_fetch_allowed=FALSE,original_gate="HOLD",candidate_profile="AWS_UNAPPROVED",id=2026020586,events=length(v),max_abs_error=max(abs(v-expected)),recovered=sum(is.na(ref$xg_original)),teams=lapply(sort(unique(ref$team)),function(t)list(team=t,expected=sum(expected[ref$team==t]),observed=sum(v[ref$team==t]))),status="FROZEN_REPLAY_MATCH")
write_json(rep,"candidate-replay.json",auto_unbox=TRUE,pretty=TRUE,digits=NA)
print(rep)
