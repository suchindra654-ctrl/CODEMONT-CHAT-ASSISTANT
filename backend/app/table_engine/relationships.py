
# Configurable relationship definitions.
# Logical table names are resolved to uploaded SQL table names.

TABLE_RELATIONSHIPS = [
    {
        "parent": "customers",
        "child": "orders",
        "parent_key": "customer_id",
        "child_key": "customer_id"
    },
    {
        "parent": "stores",
        "child": "orders",
        "parent_key": "store_id",
        "child_key": "store_id"
    },
    {
        "parent": "orders",
        "child": "order_items",
        "parent_key": "order_id",
        "child_key": "order_id"
    },
    {
        "parent": "products",
        "child": "order_items",
        "parent_key": "product_id",
        "child_key": "product_id"
    },
    {
        "parent": "order_items",
        "child": "returns",
        "parent_key": "order_item_id",
        "child_key": "order_item_id"
    }
]
