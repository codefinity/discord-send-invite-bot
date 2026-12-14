"""The Community Builder role: earned by bringing more than 20 people into the server."""

# A member who has brought more than this many people into the server with
# their invitations earns the Community Builder role (the user's choice).
# "More than": the role comes with the 21st join.
COMMUNITY_BUILDER_THRESHOLD = 20


def earns_community_builder(joined: int) -> bool:
    """Whether a member with this many people joined from their invitations has earned the role."""
    return joined > COMMUNITY_BUILDER_THRESHOLD
