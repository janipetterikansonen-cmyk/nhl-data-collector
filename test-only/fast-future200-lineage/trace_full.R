# Offline, original NHL raw + observed aggregated CHANGE rows, not new shift-source evidence.
stopifnot(Sys.getenv("GITHUB_REF")=="refs/heads/test-only/xg-replay59-20261225")
library(fastRhockey)
stopifnot(as.character(packageVersion("fastRhockey"))=="1.0.0",as.character(getRversion())=="4.6.2")
ns <- asNamespace("fastRhockey")
out <- "lineage-evidence";dir.create(out,showWarnings=FALSE)
capture <- function(pbp) {
  stopifnot(is.data.frame(pbp),all(c("eventId","sortOrder","event_idx","event_id") %in% names(pbp)))
  cols <- c("eventId","sortOrder","event_idx","event_id","event_type","period","period_type","period_time","event_team_abbr","event_player_1_id","event_goalie_id","secondary_type","x","y","game_id")
  stopifnot(all(cols %in% names(pbp)))
  .GlobalEnv$.full_capture[[length(.GlobalEnv$.full_capture)+1L]] <- pbp[,cols,drop=FALSE]
}
assign(".full_capture_fn",capture,.GlobalEnv)
trace(".finalize_columns",tracer=quote(.GlobalEnv$.full_capture_fn(pbp)),where=ns,print=FALSE)
trace(".retry_request",tracer=quote(stop("OFFLINE_LINEAGE_NETWORK_BLOCKED",call.=FALSE)),where=ns,print=FALSE)
orig <- get("nhl_game_shifts",ns)
# Replace only the aggregate-input acquisition in memory; no installed package file is edited.
unlockBinding("nhl_game_shifts",ns)
assign("nhl_game_shifts",function(game_id,detailed=FALSE){
  stopifnot(game_id==.GlobalEnv$.frozen_game,!detailed)
  .GlobalEnv$.shift_calls <- .GlobalEnv$.shift_calls+1L
  .GlobalEnv$.frozen_shifts
},ns)
lockBinding("nhl_game_shifts",ns)
verdicts<-list()
for(g in c(2026020319L,2026020487L)){
  .GlobalEnv$.full_capture<-list()
  .GlobalEnv$.frozen_game<-g
  .GlobalEnv$.shift_calls<-0L
  dir <- file.path("frozen-input","source-snapshot-evidence",as.character(g))
  raw <- jsonlite::fromJSON(file.path(dir,"official-before.json"),simplifyVector=TRUE,flatten=TRUE)
  prev <- jsonlite::fromJSON(file.path(dir,"fast-raw.json"),simplifyVector=TRUE)
  stopifnot(raw$id==g,raw$gameState=="OFF")
  result<-tryCatch({
    roster<-get(".parse_game_rosters",ns)(raw)
    parsed<-get(".parse_plays",ns)(raw$plays,raw$homeTeam$abbrev,raw$awayTeam$abbrev,raw$homeTeam$id,raw$awayTeam$id,g,as.character(raw$season),"R")
    # event_team is required by the original integration interface but not consumed:
    # original integration selects only names(pbp), and parsed PBP has no event_team.
    stopifnot(!("event_team" %in% names(parsed)))
    cols <- c("event_type","event","period","period_time","period_seconds","game_seconds","game_seconds_remaining","num_on","players_on","ids_on","num_off","players_off","ids_off")
    stopifnot(all(cols %in% names(prev)))
    shifts<-prev[prev$event_type=="CHANGE",cols,drop=FALSE]
    stopifnot(nrow(shifts)>0L,all(shifts$event_type=="CHANGE"),!anyNA(shifts$game_seconds),!anyNA(shifts$ids_on),!anyNA(shifts$ids_off))
    shifts$event_team<-NA_character_
    .GlobalEnv$.frozen_shifts<-shifts
    stopifnot(!any(c("xg","eventId","sortOrder","event_idx","event_id") %in% names(shifts)))
    # All official events come from untouched NHL PBP, not archived fast rows.
    d<-get(".build_pbp",ns)(raw,roster,g,TRUE)
    stopifnot(.GlobalEnv$.shift_calls==1L,length(.GlobalEnv$.full_capture)==1L,nrow(d)==nrow(prev))
    # Do not stop before retaining direct trace if output has a difference.
    jsonlite::write_json(d,file.path(out,paste0(g,"-replay-fast-raw.json")),auto_unbox=TRUE,na="null",digits=NA)
    jsonlite::write_json(.GlobalEnv$.full_capture[[1]],file.path(out,paste0(g,"-direct-lineage.json")),auto_unbox=TRUE,na="null",null="null",digits=NA)
    list(id=g,status="OFFLINE_AGGREGATE_REPLAY_COMPLETE",real_original_shift_response_available=FALSE,shift_rows=nrow(shifts),official_rows=nrow(parsed),output_rows=nrow(d),shift_boundary_calls=.GlobalEnv$.shift_calls,event_team_discarded=TRUE)
  },error=function(e)list(id=g,status="HOLD",error=conditionMessage(e)))
  verdicts[[length(verdicts)+1L]]<-result;print(result)
}
unlockBinding("nhl_game_shifts",ns);assign("nhl_game_shifts",orig,ns);lockBinding("nhl_game_shifts",ns)
untrace(".retry_request",where=ns);untrace(".finalize_columns",where=ns)
jsonlite::write_json(list(scope="TEST_ONLY_OFFLINE_AGGREGATE_REPLAY",production_approved=FALSE,nhl_calls=0L,real_locks=0L,results=verdicts),file.path(out,"full-trace-summary.json"),auto_unbox=TRUE,pretty=TRUE)
stopifnot(all(vapply(verdicts,function(x)x$status=="OFFLINE_AGGREGATE_REPLAY_COMPLETE",logical(1))))
