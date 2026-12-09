import pandas as pd
import boto3
from dotenv import load_dotenv

load_dotenv()

REQUIRED_COLUMNS = {
    "customers": ["customer_id", "name", "country", "signup_date"],
    "products": ["product_id", "product_name", "category", "price"],
    "orders": ["order_id", "customer_id", "product_id", "quantity", "order_date"],
}


def standardize_types(data: pd.DataFrame, dataset_name: str) -> pd.DataFrame:
    # Convert columns to expected output and validate basic data quality.
    data = data.copy()

    if dataset_name == "customers":
        data["customer_id"] = data["customer_id"].astype("string")
        data["name"] = data["name"].astype("string")
        data["country"] = data["country"].astype("string")
        data["signup_date"] = pd.to_datetime(data["signup_date"], errors="raise")

    elif dataset_name == "products":
        data["product_id"] = data["product_id"].astype("string")
        data["product_name"] = data["product_name"].astype("string")
        data["category"] = data["category"].astype("string")
        data["price"] = pd.to_numeric(data["price"], errors="raise")

    elif dataset_name == "orders":
        data["order_id"] = data["order_id"].astype("string")
        data["customer_id"] = data["customer_id"].astype("string")
        data["product_id"] = data["product_id"].astype("string")
        data["quantity"] = pd.to_numeric(data["quantity"], errors="raise").astype("int64")
        data["order_date"] = pd.to_datetime(data["order_date"], errors="raise")

    else:
        raise ValueError(f"Unknown dataset: {dataset_name}")

    return data


def validate_data_quality(data: pd.DataFrame, dataset_name: str) -> None:
    # Define required columns and business ID
    validation_rules = {
        "customers": {
            "required": ["customer_id", "name", "country", "signup_date"],
            "unique": "customer_id",
            "date": ["signup_date"],
        },
        "products": {
            "required": ["product_id", "product_name", "category", "price"],
            "unique": "product_id",
            "date": [],
        },
        "orders": {
            "required": ["order_id", "customer_id", "product_id", "quantity", "order_date"],
            "unique": "order_id",
            "date": ["order_date"],
        },
    }

    if dataset_name not in validation_rules:
        raise ValueError(f"Unknown Dataset: {dataset_name}")

    rules = validation_rules[dataset_name]

    # Check missing values
    missing_values_dataframe = data[rules["required"]]
    missing_values_series = missing_values_dataframe.isna().sum()
    missing_values_series = missing_values_series[missing_values_series > 0]

    if not missing_values_series.empty:
        raise ValueError(
            f"{dataset_name} contains missing values: "
            f"{missing_values_series.to_dict()}"
        )

    # Check unique business ID
    unique_column = rules["unique"]
    if data[unique_column].duplicated().any():
        duplicate_count = int(data[unique_column].duplicated().sum())
        raise ValueError(
            f"{dataset_name} contains {duplicate_count} duplicate values in '{unique_column}'"
        )

    # Check date columns are valid datetime
    for date_column in rules["date"]:
        if not pd.api.types.is_datetime64_any_dtype(data[date_column]):
            raise ValueError(
                f"{dataset_name} column '{date_column}' must be a valid datetime"
            )

    print(f"Data quality validation passed for: {dataset_name}")


def transform_data(
    bucket_name: str,
    input_key: str,
    output_key: str,
    dataset_name: str,
) -> None:
    """Validate, deduplicate, and save a dataset as Parquet in S3."""
    input_path = f"s3://{bucket_name}/{input_key}"
    output_path = f"s3://{bucket_name}/{output_key}"

    if dataset_name not in REQUIRED_COLUMNS:
        raise ValueError(f"Unknown dataset: {dataset_name}")

    data = pd.read_csv(input_path, dtype=str)

    # Validate that the dataset contains records
    if data.empty:
        raise ValueError(f"{dataset_name} dataset is empty")

    # Validate required columns
    missing_columns = set(REQUIRED_COLUMNS[dataset_name]) - set(data.columns)
    if missing_columns:
        raise ValueError(
            f"{dataset_name} is missing required columns: "
            f"{sorted(missing_columns)}"
        )

    dataframe = standardize_types(data, dataset_name)

    rows_before = len(dataframe)
    dataframe = dataframe.drop_duplicates()
    rows_removed = rows_before - len(dataframe)
    print(f"Dataset: {dataset_name}")
    print(f"Rows read: {rows_before}")
    print(f"Duplicate rows removed: {rows_removed}")

    validate_data_quality(dataframe, dataset_name)

    # Store parquet data
    dataframe.to_parquet(output_path, index=False)
    print(f"Saved to: {output_path}")

    s3 = boto3.client("s3", region_name="eu-west-1")
    s3.head_object(Bucket=bucket_name, Key=output_key)
    print(f"Validation passed: s3://{bucket_name}/{output_key} exists")