"""关联证据的持久化口径，由离线重建与财务核对共同使用。"""

from .source_fields import keep_fields, record_values

EVIDENCE_FIELDS = {
    "version",
    "account",
    "declarationId",
    "readAt",
    "status",
    "issues",
    "mode",
    "baseSyncedAt",
    "localLineDiagnostics",
    "localRelationVersion",
    "localRelationRebuiltAt",
}
RAW_FIELDS = {
    "id",
    "declarationId",
    "plId",
    "packingId",
    "companyId",
    "fulfillmentId",
    "fulfillmentLine",
    "itemId",
    "name",
    "sourceQuantity",
    "declarationQuantity",
    "declarationUnitId",
    "declarationModel",
    "parentPurchaseId",
    "isInactive",
    "isinactive",
}
PACKING_FIELDS = {
    "id",
    "isInactive",
    "isinactive",
    "custrecord_swc_declare_record",
    "custrecord_swc_so_lineid",
    "custrecord_swc_sublist_createdfrom",
    "custrecord_swc_sublist_fulreq_lineid",
    "custrecord_swc_sublist_fulreq_tranid",
    "custrecord_swc_sublist_itemid",
    "custrecord_swc_sublist_packingmain",
    "custrecord_swc_sublist_protranid",
    "custrecord_swc_sublist_purchaseorderhead",
    "custrecord_swc_sublist_purchasesource",
    "custrecord_swc_sublist_quantity",
    "custrecord_swc_sublist_actualpackingqty",
    "custrecord_swc_sublist_unit",
}
PURCHASE_LINK_FIELDS = {
    "previousdoc",
    "previousline",
    "nextdoc",
    "nextline",
    "linktype",
    "previoustype",
    "nexttype",
}
PARENT_LINE_FIELDS = {
    "transaction",
    "id",
    "uniquekey",
    "item",
    "quantity",
    "units",
    "unitname",
    "foreignamount",
    "mainline",
    "taxline",
}
COMPARISON_FIELDS = {"digest", "ready", "reason", "requestId", "readCompletedAt"}


def stored_relation_evidence(evidence):
    stored = keep_fields(evidence, EVIDENCE_FIELDS)
    stored.update(
        rawLines=[record_values(row, RAW_FIELDS) for row in evidence.get("rawLines", [])],
        packingLines=[record_values(row, PACKING_FIELDS) for row in evidence.get("packingLines", [])],
        purchaseLinks=[record_values(row, PURCHASE_LINK_FIELDS) for row in evidence.get("purchaseLinks", [])],
        parentLines=[
            record_values(row, PARENT_LINE_FIELDS)
            for row in evidence.get("parentLines", [])
            if row.get("mainline") == "F" and row.get("taxline") == "F" and row.get("item")
        ],
    )
    if evidence.get("comparison"):
        stored["comparison"] = keep_fields(evidence["comparison"], COMPARISON_FIELDS)
    return stored
