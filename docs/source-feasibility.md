# Source feasibility, 27 November 2026

The proposed source is Headcount Labs’ public tech-jobs snapshot from 19 October 2026. It contains one row per job after the publisher merges related postings. Headcount Labs says it included sources whose terms allow redistribution and selected tech jobs with English title patterns. This selection can miss Thai-language titles and can include unrelated roles. [Dataset card at the reviewed revision](https://huggingface.co/datasets/HeadcountLabs/tech-jobs/blob/ecbc6879abfc723db4fc4cf70ccb19314a923afe/README.md)

## Access check

On 27 November I requested five records from the public dataset viewer, with the default configuration, train split and `location_country = 'TH'`. The anonymous request returned HTTP 200, five distinct job IDs, `num_rows_total = 554` and `partial = false`. This counts jobs whose **first listed country** is Thailand. An opening with Thailand only as a secondary location falls outside this count. [Repeat the five-row query](https://datasets-server.huggingface.co/filter?dataset=HeadcountLabs%2Ftech-jobs&config=default&split=train&where=%22location_country%22%3D%27TH%27&length=5)

| Field checked | Present in first five records |
| --- | ---: |
| Job ID, title, employer, source platform, posting URL and posting date | 5/5 each |
| First listed city | 4/5 |
| Work arrangement | 3/5 |
| Both pay endpoints | 0/5 |

The four employers were LINE MAN Wongnai, Agoda, CIMB Thailand and CP Axtra. Examples include a Bangkok credit-risk data scientist and a hybrid data engineer in Suan Luang. The five rows establish field availability. Dashboard coverage percentages should use the complete selected snapshot. [Data scientist source link](https://wongnai-media-co-ltd.breezy.hr/p/f54d8e05eb76-senior-lead-data-scientist-credit-risk) · [Data engineer source link](https://apply.workable.com/j/6897B8CD20)

## Permitted use

The database is ODbL 1.0. Headcount Labs licenses its own values under DbCL 1.0. Carry the publisher’s attribution and location credits into public outputs. For a public dashboard built from a derivative database, offer the machine-readable derivative or the complete alterations under the licence. Employer descriptions, logos and personal data require separate rights. Descriptions are absent from this release. [Publisher licence and attribution wording](https://headcountlabs.com/license/) · [Terms §§9–12](https://headcountlabs.com/terms/) · [ODbL §§4.2–4.6](https://opendatacommons.org/licenses/odbl/1-0/)

## Scope for Lead

The snapshot supports role counts, title-mentioned technologies, observed locations, pay disclosure and source lineage. Use snapshot status as of 19 October. A second run of the same input demonstrates reproducibility and adds no market observation.

Live refreshes require a separate decision. The publisher’s Thailand REST endpoint requires an organization bearer key. The free allowance is shared across the organization and paid access can be disabled with a zero-dollar cap. The public MCP service prohibits automated bulk copying. Headcount Labs reported 18,562 open jobs across all occupations and 1% pay coverage in its Thailand catalog on 24 November. Those figures have a different date and denominator from the tech snapshot. [Thailand dataset report](https://headcountlabs.com/data/job-postings-thailand/) · [Access and billing terms](https://headcountlabs.com/terms/)
