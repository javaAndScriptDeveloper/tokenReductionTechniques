# Hidden acceptance test used by the benchmark grader.
from .....order.models import Order
from ....tests.utils import get_graphql_content
from .test_order_with_where import ORDERS_WHERE_QUERY


def _numbers(response):
    data = get_graphql_content(response)
    return {edge["node"]["number"] for edge in data["data"]["orders"]["edges"]}


def _setup(order_list, staff_api_client, permission_group_manage_orders):
    order_list[0].customer_note = "Leave at the door"
    order_list[1].customer_note = "Call me"
    order_list[2].customer_note = ""
    Order.objects.bulk_update(order_list, ["customer_note"])
    permission_group_manage_orders.user_set.add(staff_api_client.user)


def test_acceptance_customer_note_eq(
    staff_api_client, permission_group_manage_orders, order_list, channel_USD
):
    _setup(order_list, staff_api_client, permission_group_manage_orders)
    response = staff_api_client.post_graphql(
        ORDERS_WHERE_QUERY, {"where": {"customerNote": {"eq": "Call me"}}}
    )
    assert _numbers(response) == {str(order_list[1].number)}


def test_acceptance_customer_note_one_of(
    staff_api_client, permission_group_manage_orders, order_list, channel_USD
):
    _setup(order_list, staff_api_client, permission_group_manage_orders)
    response = staff_api_client.post_graphql(
        ORDERS_WHERE_QUERY,
        {"where": {"customerNote": {"oneOf": ["Call me", "Leave at the door"]}}},
    )
    assert _numbers(response) == {
        str(order_list[0].number),
        str(order_list[1].number),
    }
