
from app.services.business_queries import (
    get_top_store_2025,
    get_top_customers_at_store,
    get_most_returned_product,
    get_platinum_bengaluru_laptop_customers,
    get_refund_amount_by_region
)

print("\n========== 1. TOP STORE IN 2025 ==========")
top_store = get_top_store_2025()
print(top_store)

if not top_store.empty:
    store_id = top_store.iloc[0]["store_id"]

    print("\n========== 2. TOP 3 CUSTOMERS ==========")
    print(get_top_customers_at_store(store_id))

print("\n========== 3. MOST RETURNED PRODUCT ==========")
print(get_most_returned_product())

print("\n========== 4. PLATINUM BENGALURU LAPTOP CUSTOMERS ==========")
customers = get_platinum_bengaluru_laptop_customers()
print(customers)
print("Total customers:", len(customers))

print("\n========== 5. REFUNDS BY REGION ==========")
print(get_refund_amount_by_region())
