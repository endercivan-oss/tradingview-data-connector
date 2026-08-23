# TradingView Data Connector

A Python connector to export TradingView chart data and integrate with your account.

## Features
- Export OHLC (Open, High, Low, Close) data
- Support for multiple timeframes
- CSV export functionality
- API integration ready

## Installation

```bash
pip install -r requirements.txt
```

## Usage

See `examples/` directory for usage examples.

## Project Structure

```
.
├── tradingview_connector/
│   ├── __init__.py
│   ├── connector.py
│   ├── auth.py
│   └── utils.py
├── examples/
│   └── export_data.py
├── tests/
│   └── test_connector.py
├── requirements.txt
└── README.md
```
