select *
from read_json_auto(
  '{{ env_var("THAI_JOBS_ROOT") }}/data/raw/2026-10-19/jobs.jsonl',
  format = 'newline_delimited',
  maximum_object_size = 1048576
)
