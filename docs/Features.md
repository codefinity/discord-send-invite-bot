# Features of the BOT

An **invitation** is a personal invite link that one member sends to one person. Discord only lets a bot message people who share a server with it, so the bot cannot message the person being invited. It gives the member the link instead, privately and in their DMs, and the member passes it on.

## 1. Work in one text channel
The bot works in one text channel, the **invite channel**, whose ID is set in the .env file (`INVITE_CHANNEL_ID`).
a. The bot keeps a **panel** there: one message that explains how inviting works, shows the top 10 inviters (see 5), and has three buttons: **Send an invitation**, **My invitations** and **Leaderboard**.
b. There is only ever one panel. When the bot starts, it looks through the channel's last 50 messages for the panels it posted before. It keeps the newest if nothing has been posted below it, and deletes the others. Otherwise it posts a new panel.
c. Invitations can be sent only from the invite channel. A click on a button anywhere else (for example on an old panel, after `INVITE_CHANNEL_ID` was changed) is refused, with a link to the invite channel.
d. Invitation links open the invite channel, so a new member arrives where their join is announced (see 6).

## 2. Send invitations
a. A member clicks **Send an invitation**. A popup asks **Who are you inviting?**, from 1 to 100 characters, required. Only the member sees this name, in My invitations; the bot never shows it to anyone else. Extra spaces and line breaks are removed.
b. The bot creates a new invite link that opens the invite channel and expires after **7 days** (the most Discord allows for a link that expires). It records the invitation (see 4) and shows the link to the member alone, with what to do with it and when it expires.
c. The bot also DMs the member a **shareable invitation**, in two messages:
   - first, a note for the member: who the invitation is for, and how to forward the next message;
   - then the invitation itself, written for the person invited: "You're invited to join <server> on Discord!", who sent it, the link on a line of its own, and when it expires, in UTC.
   The invitation is plain text, with no Discord formatting, so it reads the same when the member forwards it in Discord or pastes it into another app. It leaves out the name the member typed, which is their own label. The two are separate messages so that forwarding the invitation does not forward the note. The private reply links to the DM. If the member doesn't accept DMs from the server's members, the private reply says so, and tells them how to turn DMs on; the link is still in the reply.
d. Each link is for one person. Once someone joins with it, the bot records the join and deletes the link, so nobody else can use it.
e. A member can have at most **10 invitations waiting** at once: sent, not used yet, and not expired. Discord allows a server only about 1000 invite links in all, and this stops one member from using them up. The bot refuses before the popup opens, and tells the member to cancel one in My invitations or wait.
f. If the server already has as many invite links as Discord allows, the bot tells the member to ask an admin to delete some.

## 3. Totally UI driven
Members use the bot only with the panel's buttons, popups (modals) and menus. There are no commands to type. Everything the bot tells a member (their link, their invitations, the leaderboard, refusals) only that member can see, privately in the channel or in their DMs (2c). The only messages others see are the panel and the join announcements (see 6).

## 4. Record invitations, and to whom
a. The bot records each invitation in the database: who sent it, the name of the person they invited, its link's code, when it was sent and when it expires, and what became of it.
b. An invitation is **waiting** until someone joins with it (**joined**), its link expires (**expired**), or it is cancelled (**cancelled**).
c. **My invitations** shows a member, privately, how many invitations they have sent and how many people joined, waited or expired, and lists their 15 most recent invitations: who each was for, its status, the link of each waiting one, and who joined with each joined one.
d. Under the list, a menu lets the member cancel a waiting invitation. The bot deletes the link, so nobody can join with it, and records the cancellation. Only the member who sent an invitation can cancel it.
e. If someone else deletes an invitation's link in Discord (for example an admin, under Server Settings > Invites), the invitation is cancelled too.
f. Cancelled invitations do not count as sent: the link was withdrawn, and counting them would let members raise their count by sending and cancelling.

## 5. Show how many invitations each member has sent
a. The panel shows the top 10 inviters, and the whole server's numbers: invitations sent and members who joined.
b. **Leaderboard** shows every member who has sent an invitation, 20 to a page, privately, with the member's own place below.
c. Each line shows the member, how many people joined with their invitations, and how many invitations they have sent. Members are ranked by people who joined, then by invitations sent. Members with the same numbers share a rank.
d. The panel is redrawn whenever the numbers change: when an invitation is sent or cancelled, and when someone joins.

## 6. Record and show who joined
a. When a member joins the server, the bot finds which invitation's link they used, records the join against the member who sent it, with who joined and when, and deletes the link.
b. The bot posts an announcement in the invite channel that mentions the new member and their inviter, and says how many people have now joined with that inviter's invitations. Then it moves the panel below the announcement, so the buttons stay at the bottom of the channel.
c. The join also shows in the leaderboard (5), and in the inviter's My invitations (4c).
d. Discord does not tell a bot which invite link a member used. The bot counts how many times each of its links has been used, so if two members join with two invitations at almost the same moment, it may not be able to tell who used which. Each invitation then still counts as joined for its inviter, but without the member's name, and no announcement is posted.
e. If links were used while the bot was offline, the bot finds them when it starts again. They count as joined in the same way, without the member's name.
f. Members who join some other way (for example with a link an admin made) are not counted for anyone. Bots are never counted.

## 7. The Community Builder role
a. Once **more than 20** people have joined with a member's invitations, the bot gives the member the **Community Builder** role: with the 21st join. Every join counts, including those the bot recorded without the name of who joined (6d, 6e).
b. The role is set in the .env file by its ID (`COMMUNITY_BUILDER_ROLE_ID`), so renaming it in Discord changes nothing. If it is not set, nobody is given a role, and the bot says so in its log when it starts.
c. The announcement of the join that earns the role says so: "🏅 That makes @Member a @Community Builder!". The role is mentioned without pinging the members who have it. If the bot cannot tell who joined (6d), there is no announcement, but the role is still given.
d. The bot gives the role once, and records in the database that it did. If an admin takes the role away, the bot does not give it back.
e. If the bot cannot give the role (the member has left the server, the bot is not allowed to, or the role does not exist), it records nothing and tries again. When it starts, it gives the role to every member who has earned it and not been given it yet, including members who earned it before the role was set up.
f. When it starts, the bot checks that it can give the role: that the role exists, that it has the Manage Roles permission, and that its own role is above the Community Builder role. If not, it says in its log what to change.
g. The panel tells members about the role, when one is set.

## Open questions
- Should a member who joins and then leaves the server still count for their inviter? They do now.
- Should a member who rejoins (they were in the server before) count? They do now.
- Should the links open a different channel, such as a welcome channel, instead of the invite channel?
- Should the bot take the Community Builder role away again, for example if members who joined leave and the inviter drops to 20 or fewer? It doesn't now.
- The limits (10 waiting invitations, 7 days, 15 invitations in My invitations, 10 inviters on the panel) are the developer's choices. Change them in the code if they do not suit the server (see Configure.md, Fixed settings).
