"""Commands: driving ports for the use cases that change something.

A command changes Discord or the database, and returns at most what the
caller needs to reply: SendInvitation returns the new link, and RecordJoin who
joined and whose invitation they used, for the announcement.
"""
