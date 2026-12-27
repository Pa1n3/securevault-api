# Security

Each attack below has a defense in the code and a test that fails if the defense is removed.

| Attack | Defense | Test |
|---|---|---|
| **IDOR:** open another user's note by changing its id | Every note query also filters on the owner's id. Other users get a 404, so they do not learn that the note exists | `test_other_user_cannot_read_note`, `..._update_note`, `..._delete_note` |
| **Privilege escalation:** a user calls an admin endpoint | `require_admin` reads the role from the database, not from the token | `test_normal_user_is_forbidden`, `test_demoted_admin_loses_access_immediately` |
| **Token forgery:** change a JWT, or its algorithm | The signature is checked, and only the server's configured algorithm is accepted | `test_bad_tokens_are_rejected`, `test_algorithm_is_pinned` |
| **Password guessing** | 5 logins per minute per IP address. Passwords are hashed with bcrypt | `test_sixth_login_in_a_minute_is_blocked` |
| **Finding usernames through login** | Wrong username and wrong password give the same reply. bcrypt runs in both cases, so they also take the same time | `test_wrong_username_and_wrong_password_look_the_same`, `test_unknown_username_still_runs_bcrypt` |
| **Finding emails through password reset** | The reply is the same whether or not the account exists | `test_forgot_password_does_not_reveal_accounts` |
| **Using a reset token twice**, including two requests at the same moment | One SQL statement uses up the token and changes the password | `test_token_works_only_once`, `test_token_works_only_once_when_used_at_the_same_moment` |
| **Stealing reset tokens** from the database or the logs | Only a SHA-256 hash is stored. Tokens expire after 10 minutes and are printed only when `DEV_MODE` is on | `test_token_is_not_stored_in_plain_text`, `test_token_is_not_printed_by_default` |
| **SQL injection** | Values are always passed as query parameters | `test_sql_in_a_note_is_stored_as_text` |
| **Disguised uploads**, such as a script named `photo.jpg` | Extension whitelist, plus a check of the file's first bytes | `test_content_not_matching_the_extension_is_rejected` |
| **Path traversal** through a filename | Files are saved under a random UUID name | `test_path_in_filename_cannot_escape_the_folder` |
| **Leaking details through errors** | Unexpected errors return a fixed message. Validation errors do not repeat the input | `test_unexpected_error_does_not_leak_details`, `test_validation_errors_do_not_repeat_the_input` |

## Known limits

- Registration says when a username or email is taken, so it reveals existing accounts. Fixing this needs email confirmation, and the project does not send email.
- Forgot-password is slightly slower for registered emails, because it saves a token.
- Rate limits are kept in memory per IP address. They reset on restart and are not shared between servers. Behind a proxy, all users would share one limit unless the proxy's client address is trusted.
- A password reset does not cancel tokens that were already issued. Existing logins last until they expire (30 minutes by default), and other unused reset tokens last up to 10 minutes.
- bcrypt only uses the first 72 bytes of a password.
- The upload check reads only the start of a file. It is not a virus scan.
- The server receives a whole upload into a temporary file before checking its size. A deployment should also set a limit in its proxy.
- The API does not provide HTTPS. A deployment needs a proxy that does.

## Reporting a problem

This is a portfolio project and is not running anywhere public. If you find a vulnerability, please open an issue.
