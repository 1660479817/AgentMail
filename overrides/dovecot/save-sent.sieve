require ["fileinto", "mailbox"];

# Must run before Mailu default.sieve (which rewrites Delivered-To from envelope).
# Match Postfix sender_bcc copies addressed to localpart+sent@domain.
if anyof (
  header :contains "X-Original-To" "+sent@",
  header :contains "Delivered-To" "+sent@"
) {
  fileinto :create "Sent";
  stop;
}
