"""Store orders charge the catalog total, refunds follow a cancel or a delete, and points rows match orders."""

import uuid

import pytest
from sqlalchemy import event, func

from tests.contract.conftest import MEMBER_EMAIL


@pytest.fixture
def db(app):
    from core.db import db_connect

    session = db_connect.SessionLocal()
    yield session
    session.close()


@pytest.fixture
def mug(app):
    """A 300-point product in SoDA with stock 10, and 1000 points for Alice. Both are removed after the test."""
    from core.db import db_connect
    from modules.members.models import User
    from modules.organizations.models import Organization
    from modules.points.models import Points
    from modules.points.submodules.store.models import Order, OrderItem, Product

    session = db_connect.SessionLocal()
    soda = session.query(Organization).filter_by(prefix="soda").one()
    alice = session.query(User).filter_by(email=MEMBER_EMAIL).one()
    product = Product(organization_id=soda.id, name="Mug", description="", price=300, stock=10)
    top_up = Points(user_id=alice.id, organization_id=soda.id, points=1000, event="Top up", awarded_by_officer="test")
    session.add_all([product, top_up])
    session.commit()
    product_id, top_up_id = product.id, top_up.id
    session.close()
    yield product_id
    session = db_connect.SessionLocal()
    order_ids = [row.order_id for row in session.query(OrderItem.order_id).filter_by(product_id=product_id)]
    for order_id in order_ids:
        session.query(Points).filter(Points.event.like(f"% - Order #{order_id}")).delete(synchronize_session=False)
    session.query(OrderItem).filter_by(product_id=product_id).delete(synchronize_session=False)
    session.query(Order).filter(Order.id.in_(order_ids)).delete(synchronize_session=False)
    session.query(Points).filter_by(id=top_up_id).delete(synchronize_session=False)
    session.query(Product).filter_by(id=product_id).delete(synchronize_session=False)
    session.commit()
    session.close()


def _balance(db) -> float:
    from modules.members.models import User
    from modules.points.models import Points

    db.expire_all()
    alice = db.query(User).filter_by(email=MEMBER_EMAIL).one()
    org_id = alice.memberships[0].organization_id
    return float(db.query(func.sum(Points.points)).filter_by(user_id=alice.id, organization_id=org_id).scalar() or 0)


def _stock(db, product_id) -> int:
    from modules.points.submodules.store.models import Product

    db.expire_all()
    return db.get(Product, product_id).stock


def _orders(db) -> int:
    from modules.points.submodules.store.models import Order

    db.expire_all()
    return db.query(Order).count()


def _checkout(client, clerk_headers, product_id, total, price=300, quantity=1):
    body = {"total_amount": total, "items": [{"product_id": product_id, "quantity": quantity, "price": price}]}
    return client.post("/api/storefront/soda/checkout", json=body, headers=clerk_headers)


@pytest.mark.parametrize("total", [-300, "abc", 0.0, [], "nan"])
def test_checkout_refuses_a_bad_total(client, clerk_headers, db, mug, total):
    before = _balance(db)
    assert _checkout(client, clerk_headers, mug, total).status_code == 400
    assert _balance(db) == before
    assert _stock(db, mug) == 10


def test_checkout_charges_the_catalog_total(client, clerk_headers, db, mug):
    before = _balance(db)
    response = _checkout(client, clerk_headers, mug, total=0.5, price=0.5)
    assert response.status_code == 201
    assert response.get_json()["points_deducted"] == 300
    assert response.get_json()["order"]["total_amount"] == 300
    assert _balance(db) == before - 300
    assert _stock(db, mug) == 9


def test_checkout_charges_each_unit(client, clerk_headers, db, mug):
    before = _balance(db)
    response = _checkout(client, clerk_headers, mug, total=600, quantity=2)
    assert response.status_code == 201
    assert _balance(db) == before - 600


def test_checkout_refuses_a_charge_above_the_balance(client, clerk_headers, db, mug):
    before = _balance(db)
    quantity = int(before // 300) + 1
    response = _checkout(client, clerk_headers, mug, total=1, price=300, quantity=quantity)
    assert response.status_code == 400
    assert "Insufficient points" in response.get_json()["error"]
    assert _balance(db) == before
    assert _stock(db, mug) == 10


def test_checkout_writes_nothing_if_the_charge_fails(client, clerk_headers, db, mug, monkeypatch):
    from modules.points.models import Points

    calls: list[int] = []

    def fail(self, **kwargs):
        calls.append(1)
        raise RuntimeError("points write failed")

    orders = _orders(db)
    monkeypatch.setattr(Points, "__init__", fail)
    assert _checkout(client, clerk_headers, mug, total=300).status_code == 500
    assert calls == [1], "a crash in the view is not retried as another sign-in"
    monkeypatch.undo()
    assert _orders(db) == orders
    assert _stock(db, mug) == 10


def test_cancel_refunds_once_and_restocks(client, clerk_headers, officer_headers, db, mug):
    before = _balance(db)
    order_id = _checkout(client, clerk_headers, mug, total=300).get_json()["id"]
    path = f"/api/storefront/soda/orders/{order_id}"

    assert client.put(path, json={"status": "cancelled"}, headers=officer_headers).status_code == 200
    assert _balance(db) == before
    assert _stock(db, mug) == 10

    assert client.put(path, json={"status": "cancelled"}, headers=officer_headers).status_code == 200
    assert client.put(path, json={"status": "pending"}, headers=officer_headers).status_code == 409
    assert client.delete(path, headers=officer_headers).status_code == 200
    assert _balance(db) == before
    assert _stock(db, mug) == 10


def test_delete_refunds_and_restocks(client, clerk_headers, officer_headers, db, mug):
    before = _balance(db)
    order_id = _checkout(client, clerk_headers, mug, total=300).get_json()["id"]
    assert client.delete(f"/api/storefront/soda/orders/{order_id}", headers=officer_headers).status_code == 200
    assert _balance(db) == before
    assert _stock(db, mug) == 10


def test_order_tools_refund(client, clerk_headers, db, mug):
    from modules.points.submodules.store import service

    before = _balance(db)
    first = _checkout(client, clerk_headers, mug, total=300).get_json()["order"]
    second = _checkout(client, clerk_headers, mug, total=300).get_json()["order"]
    org_id = 1
    service.update_orders(db, org_id, [first["id"]], {"status": "cancelled"})
    service.delete_orders(db, org_id, [first["id"], second["id"]])
    assert _balance(db) == before
    assert _stock(db, mug) == 10


def _member_order(member_client, product_id, quantity=1, price=300):
    body = {
        "total_amount": price * quantity,
        "items": [{"product_id": product_id, "quantity": quantity, "price": price}],
    }
    return member_client.post("/api/storefront/soda/members/orders", json=body)


def _purchase_rows(db) -> int:
    from modules.points.models import Points

    db.expire_all()
    return db.query(Points).filter(Points.event.like("Storefront Purchase - Order #%")).count()


def test_member_order_holds_the_points(member_client, db, mug):
    before = _balance(db)
    response = _member_order(member_client, mug)
    assert response.status_code == 201
    body = response.get_json()
    assert body["order"]["status"] == "pending"
    assert body["points_held"] == 300
    assert body["message"] == "Order created successfully"
    assert _balance(db) == before - 300
    assert _stock(db, mug) == 9


def test_member_order_above_the_balance_writes_nothing(member_client, db, mug):
    before = _balance(db)
    orders, purchases = _orders(db), _purchase_rows(db)
    response = _member_order(member_client, mug, quantity=int(before // 300) + 1)
    assert response.status_code == 400
    assert response.get_json()["error"].startswith("Insufficient points. You have ")
    assert _balance(db) == before
    assert _stock(db, mug) == 10
    assert _orders(db) == orders
    assert _purchase_rows(db) == purchases


def test_cancel_of_a_member_order_gives_back_the_hold_once(member_client, officer_headers, client, db, mug):
    before = _balance(db)
    path = f"/api/storefront/soda/orders/{_member_order(member_client, mug).get_json()['id']}"
    assert client.put(path, json={"status": "cancelled"}, headers=officer_headers).status_code == 200
    assert _balance(db) == before
    assert _stock(db, mug) == 10
    again = client.put(path, json={"status": "cancelled"}, headers=officer_headers)
    assert again.status_code == 200
    deleted = client.delete(path, headers=officer_headers)
    assert deleted.status_code == 200
    assert _balance(db) == before


def test_delete_of_a_pending_member_order_gives_back_the_hold(member_client, officer_headers, client, db, mug):
    before = _balance(db)
    path = f"/api/storefront/soda/orders/{_member_order(member_client, mug).get_json()['id']}"
    deleted = client.delete(path, headers=officer_headers)
    assert deleted.status_code == 200
    assert _balance(db) == before
    assert _stock(db, mug) == 10


def test_an_old_pending_order_with_no_hold_cancels_with_no_refund(officer_headers, client, db, mug):
    from modules.points.submodules.store.models import Order, OrderItem

    before = _balance(db)
    alice_id = db.query(Order.user_id).filter_by(organization_id=1).first().user_id
    order = Order(organization_id=1, user_id=alice_id, total_amount=300, status="pending")
    db.add(order)
    db.flush()
    db.add(OrderItem(organization_id=1, order_id=order.id, product_id=mug, quantity=1, price_at_time=300))
    db.commit()
    listed = client.get("/api/storefront/soda/orders", headers=officer_headers).get_json()
    assert next(row for row in listed if row["id"] == order.id)["points_held"] == 0
    path = f"/api/storefront/soda/orders/{order.id}"
    assert client.put(path, json={"status": "cancelled"}, headers=officer_headers).status_code == 200
    assert _balance(db) == before


def test_the_order_list_shows_the_points_each_order_holds(member_client, officer_headers, client, db, mug):
    held = _member_order(member_client, mug).get_json()["id"]
    cancelled = _member_order(member_client, mug).get_json()["id"]
    client.put(f"/api/storefront/soda/orders/{cancelled}", json={"status": "cancelled"}, headers=officer_headers)
    listed = {row["id"]: row for row in client.get("/api/storefront/soda/orders", headers=officer_headers).get_json()}
    assert listed[held]["points_held"] == 300
    assert listed[cancelled]["points_held"] == 0
    mine = {row["id"]: row for row in member_client.get("/api/storefront/soda/members/orders").get_json()}
    assert mine[held]["points_held"] == 300


def test_member_order_uses_the_catalog_total(member_client, db, mug):
    body = {"total_amount": 1, "items": [{"product_id": mug, "quantity": 2, "price": 1}]}
    response = member_client.post("/api/storefront/soda/members/orders", json=body)
    assert response.status_code == 201
    assert response.get_json()["order"]["total_amount"] == 600


def test_member_reads_own_order(member_client, client, clerk_headers, mug):
    order_id = _checkout(client, clerk_headers, mug, total=300).get_json()["id"]
    response = member_client.get(f"/api/storefront/soda/members/orders/{order_id}")
    assert response.status_code == 200
    assert response.get_json()["id"] == order_id


def test_member_cannot_read_another_members_order(member_client, db):
    from modules.members.models import User
    from modules.points.submodules.store.models import Order

    bob = db.query(User).filter_by(email="bob@asu.edu").one()
    order = Order(organization_id=1, user_id=bob.id, total_amount=5, status="pending")
    db.add(order)
    db.commit()
    try:
        assert member_client.get(f"/api/storefront/soda/members/orders/{order.id}").status_code == 404
    finally:
        db.delete(order)
        db.commit()


def test_delete_of_a_product_with_orders_is_refused(client, officer_headers, db):
    from modules.points.submodules.store import service
    from modules.points.submodules.store.models import OrderItem

    product_id = db.query(OrderItem.product_id).first().product_id
    response = client.delete(f"/api/storefront/soda/products/{product_id}", headers=officer_headers)
    assert response.status_code == 409
    assert "has orders" in response.get_json()["error"]
    with pytest.raises(service.StoreError) as raised:
        service.delete_products(db, 1, [product_id])
    assert raised.value.status == 409
    assert service.product(db, product_id, 1) is not None


def test_global_leaderboard_groups_every_selected_column(client, app):
    from core.db import db_connect

    statements = []

    def record(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(db_connect.engine, "before_cursor_execute", record)
    try:
        assert client.get("/api/public/leaderboard").status_code == 200
    finally:
        event.remove(db_connect.engine, "before_cursor_execute", record)
    grouped = [statement for statement in statements if "GROUP BY" in statement and "curr_sem_points" in statement]
    assert grouped
    group_by = grouped[0].split("GROUP BY", 1)[1].split("ORDER BY", 1)[0]
    assert "users.id" in group_by
    assert "users.name" in group_by


def test_csv_import_adds_the_membership(app, db):
    from modules.members.models import User, UserOrganizationMembership
    from modules.organizations.models import Organization
    from modules.points.models import Points
    from modules.points.submodules.checkins.csv_import import process_csv_in_background

    soda = db.query(Organization).filter_by(prefix="soda").one()
    ais = db.query(Organization).filter_by(prefix="ais").one()
    carol = User(username="carol", email="carol@asu.edu", name="Carol", uuid="00000000-0000-0000-0000-0000000000c0")
    db.add(carol)
    db.flush()
    db.add(UserOrganizationMembership(user_id=carol.id, organization_id=ais.id))
    db.commit()
    try:
        csv_text = "First Name,Last Name,Email,Checked-In Date\nCarol,C,carol@asu.edu,2026-10-01\n"
        process_csv_in_background(csv_text, "Hack Night", 10, "soda")
        db.expire_all()
        member = db.query(UserOrganizationMembership).filter_by(user_id=carol.id, organization_id=soda.id).first()
        assert member is not None and member.is_active
        assert db.query(Points).filter_by(user_id=carol.id, organization_id=soda.id).count() == 1
    finally:
        db.query(Points).filter_by(user_id=carol.id).delete()
        db.query(UserOrganizationMembership).filter_by(user_id=carol.id).delete()
        db.query(User).filter_by(id=carol.id).delete()
        db.commit()


def test_two_orders_at_once_cannot_spend_the_same_points(app):
    import threading

    from core.db import db_connect
    from modules.members.models import User
    from modules.points.models import Points
    from modules.points.submodules.store import service
    from modules.points.submodules.store.models import Order, OrderItem, Product

    with db_connect.SessionLocal() as db:
        dana = User(username="dana-race", email="dana-race@asu.edu", name="Dana", uuid=str(uuid.uuid4()))
        db.add(dana)
        db.flush()
        products = [Product(organization_id=1, name=name, price=300, stock=5) for name in ("Cap", "Pin")]
        db.add_all([Points(user_id=dana.id, organization_id=1, points=300), *products])
        db.commit()
        dana_id, product_ids = dana.id, [product.id for product in products]

    results: list[str] = []
    ready = threading.Barrier(2)

    def buy(product_id):
        db = db_connect.SessionLocal()
        try:
            items, priced = service.price_items(db, 1, [{"product_id": product_id, "quantity": 1, "price": 300}])
            ready.wait(timeout=10)
            dana = db.get(User, dana_id)
            assert dana is not None
            service.place_order(db, 1, dana, items, priced, status="pending")
            results.append("placed")
        except service.StoreError as error:
            results.append(error.message)
        finally:
            db.close()

    threads = [threading.Thread(target=buy, args=(product_id,)) for product_id in product_ids]
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=20)
        assert sorted(results)[1] == "placed"
        assert sorted(results)[0].startswith("Insufficient points")
    finally:
        with db_connect.SessionLocal() as db:
            order_ids = [id.id for id in db.query(Order.id).filter_by(user_id=dana_id)]
            db.query(OrderItem).filter(OrderItem.order_id.in_(order_ids)).delete(synchronize_session=False)
            db.query(Order).filter(Order.id.in_(order_ids)).delete(synchronize_session=False)
            db.query(Points).filter_by(user_id=dana_id).delete()
            db.query(Product).filter(Product.id.in_(product_ids)).delete(synchronize_session=False)
            db.query(User).filter_by(id=dana_id).delete()
            db.commit()


@pytest.mark.parametrize(
    ("items", "status", "message"),
    [
        ([], 400, "Order items are required"),
        ("mug", 400, "Order items are required"),
        ([{"product_id": "{mug}", "quantity": 1}], 400, "must have product_id, quantity, and price"),
        (["mug"], 400, "must have product_id, quantity, and price"),
        ([{"product_id": "{mug}", "quantity": "one", "price": 300}], 400, "numeric product_id"),
        ([{"product_id": "{mug}", "quantity": 0, "price": 300}], 400, "at least 1"),
        ([{"product_id": 999999, "quantity": 1, "price": 300}], 404, "Product 999999 not found"),
        ([{"product_id": "{mug}", "quantity": 11, "price": 300}], 400, "Insufficient stock"),
        (
            [
                {"product_id": "{mug}", "quantity": 6, "price": 300},
                {"product_id": "{mug}", "quantity": 5, "price": 300},
            ],
            400,
            "Insufficient stock",
        ),
    ],
)
def test_checkout_refuses_bad_items(client, clerk_headers, db, mug, items, status, message):
    if isinstance(items, list):
        items = [{**i, "product_id": mug} if isinstance(i, dict) and i["product_id"] == "{mug}" else i for i in items]
    before = _balance(db)
    response = client.post(
        "/api/storefront/soda/checkout", json={"total_amount": 300, "items": items}, headers=clerk_headers
    )
    assert response.status_code == status and message in response.get_json()["error"]
    assert _balance(db) == before and _stock(db, mug) == 10


def test_checkout_refuses_a_true_total(client, clerk_headers, db, mug):
    assert _checkout(client, clerk_headers, mug, True).status_code == 400


def test_checkout_refuses_a_product_of_another_org(client, clerk_headers, db, mug):
    from modules.organizations.models import Organization
    from modules.points.submodules.store.models import Product

    ais = db.query(Organization).filter_by(prefix="ais").one()
    other = Product(organization_id=ais.id, name="AIS mug", description="", price=300, stock=10)
    db.add(other)
    db.commit()
    try:
        assert _checkout(client, clerk_headers, other.id, 300).status_code == 404
    finally:
        db.delete(other)
        db.commit()
