"""Default privilege sets of the built-in roles, from Esri's ArcGIS Enterprise 11.4 documentation
("Privileges granted to roles", enterprise.arcgis.com/en/portal/11.4/administer/linux/privileges-for-roles-orgs.htm).

Portal does not return the privileges of built-in roles through its REST API (the per-role privileges
resource is for custom roles only). These sets are the last fallback, shown to the user as
"default set per Esri docs". Only the User and Publisher roles are listed: the Administrator set is
too large and version dependent to copy from a document, so it is read live when the signed-in
member is an administrator and is otherwise reported as unavailable.
"""

USER = [
    "portal:user:viewOrgUsers",
    "portal:user:createGroup",
    "portal:user:joinGroup",
    "portal:user:viewOrgGroups",
    "portal:user:createItem",
    "portal:user:viewOrgItems",
    "portal:user:shareToGroup",
    "portal:user:shareToOrg",
    "portal:user:shareToPublic",
    "portal:user:shareGroupToOrg",
    "portal:user:shareGroupToPublic",
    "premium:user:geocode",
    "premium:user:networkanalysis",
    "premium:user:spatialanalysis",
    "premium:user:geoenrichment",
    "features:user:edit",
]
PUBLISHER = sorted(
    set(
        USER
        + [
            "portal:publisher:publishFeatures",
            "portal:publisher:publishTiles",
            "portal:publisher:publishScenes",
            "portal:publisher:publishDynamicImagery",
            "portal:publisher:publishServerServices",
            "portal:publisher:publishKnowledgeGraph",
            "portal:publisher:registerDataStores",
            "portal:publisher:bulkPublishFromDataStores",
            "portal:publisher:PublishVideo",
            "portal:publisher:publishLivestreamVideo",
            "premium:publisher:rasteranalysis",
        ]
    )
)

DEFAULT_SETS: dict[str, list[str]] = {"org_user": sorted(USER), "org_publisher": PUBLISHER}
