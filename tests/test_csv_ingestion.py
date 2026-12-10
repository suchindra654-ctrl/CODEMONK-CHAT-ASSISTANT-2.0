import pytest

from app.ingestion.csv_parser import parse_uploaded_csv


def test_csv_headers_are_normalized_and_unexpected_columns_preserved():
    table_name, dataframe = parse_uploaded_csv(
        "order_items.csv",
        b" ORDER_ID , PRODUCT_ID , order_item_id , extra_metric\n"
        b"O1,P1,I1,4\n"
    )

    assert table_name == "order_items"
    assert list(dataframe.columns) == [
        "order_id",
        "product_id",
        "order_item_id",
        "extra_metric"
    ]
    assert dataframe.iloc[0]["extra_metric"] == 4


@pytest.mark.parametrize(
    ("filename", "content", "message"),
    [
        ("customers.csv", b"", "header"),
        ("customers.csv", b"customer_id, CUSTOMER_ID\n1,2\n", "duplicate"),
        ("customers.csv", b"full_name,home_city\nA,B\n", "join columns"),
        ("orders.csv", b"order_id,customer_id\n1,2\n", "store_id"),
        ("valid.csv", b"a,b\n1,\"unfinished\n", "parse")
    ]
)
def test_rejects_invalid_csv(filename, content, message):
    with pytest.raises(ValueError, match=message):
        parse_uploaded_csv(filename, content)


def test_invalid_date_in_filename_is_not_treated_as_a_date():
    from app.ingestion.document_processor import extract_document_date

    assert extract_document_date(
        "VoltKart_Return_Policy_2025-99-99.txt",
        "No date in document."
    ) is None


def test_chunk_parameters_are_validated():
    from app.ingestion.document_processor import split_into_chunks

    with pytest.raises(ValueError, match="chunk_size"):
        split_into_chunks("content", chunk_size=10, overlap=10)
