# Security

Each attack below has a defense in the code and a test that fails if the defense is removed.

| Attack | Defense | Test |
|---|---|---|
| **IDOR:** open another user's note by changing its id | Every note query also filters on the owner's id. Other users get a 404, so they do not learn that the note exists | `test_other_user_cannot_read_note`, `..._update_note`, `..._delete_note` |
| **Privilege escalation:** a user calls an admin endpoint | `require_admin` reads the role from the database, not from the token | `test_normal_user_is_forbidden`, `test_demoted_admin_loses_access_immediately` |
| **Token forgery:** change a JWT, or its algorithm | The signature is checked, and only the server's configured algorithm is accepted | `test_bad_tokens_are_rejected`, `test_algorithm_is_pinned` |
| **Password guessing** | 5 logins per minute per IP address. Passwords are hashed with bcrypt | `test_sixth_login_in_a_minute_is_blocked` |
| **Finding usernames through login** | Wrong username and wrong password give the same reply. bcrypt runs in both cases, so they also take the same time | `test_wrong_username_and_wrong_password_look_the_same`, `test_unknown_username_still_runs_bcrypt` |
| **Finding emails through password reset** | The reply is the same whether or not the account exists. The token is saved after the reply is sent, so the time is the same too (measured by hand, not by a test) | `test_forgot_password_does_not_reveal_accounts` |
| **Using a reset token twice**, including two requests at the same moment | One SQL statement uses up the token and changes the password | `test_token_works_only_once`, `test_token_works_only_once_when_used_at_the_same_moment` |
| **Stealing reset tokens** from the database or the logs | Only a SHA-256 hash is stored. Tokens expire after 10 minutes and are printed only when `DEV_MODE` is on | `test_token_is_not_stored_in_plain_text`, `test_token_is_not_printed_by_default` |
| **Keeping access after the victim resets their password** | A reset logs out all sessions and cancels every other reset link of that user | `test_reset_logs_out_existing_sessions`, `test_reset_cancels_other_reset_links` |
| **Forging tokens with a weak or published key** | The app does not start with a `SECRET_KEY` under 32 bytes | `test_app_refuses_to_start_with_a_weak_secret_key` |
| **SQL injection** | Values are always passed as query parameters | `test_sql_in_a_note_is_stored_as_text` |
| **Disguised uploads**, such as a script named `photo.jpg` | Extension whitelist, plus a check of the file's first bytes | `test_content_not_matching_the_extension_is_rejected` |
| **Path traversal** through a filename | Files are saved under a random UUID name | `test_path_in_filename_cannot_escape_the_folder` |
| **Leaking details through errors** | Unexpected errors return a fixed message. Validation errors do not repeat the input | `test_unexpected_error_does_not_leak_details`, `test_validation_errors_do_not_repeat_the_input` |

## Known limits

- Registration says when a username or email is taken, so it reveals existing accounts. A limit of 5 registrations per minute slows this down. Fixing this needs email confirmation, and the project does not send email.
- Notes and files are not encrypted by the app. Access control protects them from other users, but anyone who can read the database or the disk can read them.
- There is no limit on how much one user can store.
- Rate limits are kept in memory per IP address. They reset on restart and are not shared between servers. Behind a proxy, all users would share one limit unless the proxy's client address is trusted.
- The upload check reads only the start of a file. It is not a virus scan.
- The server receives a whole upload into a temporary file before checking its size. A deployment should also set a limit in its proxy.
- The API does not provide HTTPS. A deployment needs a proxy that does.

## Reporting a problem

This is a portfolio project and is not running anywhere public. If you find a vulnerability, please open an issue.
