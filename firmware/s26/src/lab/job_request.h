/* SPDX-License-Identifier: GPL-2.0-or-later */
enum { JOB_REMOVE=1,JOB_RETRY_JPG,JOB_RETRY_RAW };
/* Absolute ring index and PND seal bind confirmation to the displayed
 * photo. Queue positions and DCF numbers alone can both be recycled. */
struct job_command { unsigned action, index, seal, token; };
static volatile struct job_command job_request;
static volatile unsigned job_answer,job_answer_at;
/* Submit through a one-deep mailbox. Only the watcher touches the card. */
static int job_submit(struct job_command cmd)
{
    unsigned key=cli();
    int ok=!job_request.action && cmd.seal && cmd.token==lab_cancel;
    if (ok) job_request=cmd;
    sei(key);
    return ok;
}
