from brain.project_brain import ProjectBrain
import json

updates = {
    "project_name": "Trade AI Engine",
    "broker": "Angel One SmartAPI",
    "supported_indices": [
        "NIFTY",
        "BANKNIFTY",
        "FINNIFTY",
        "SENSEX"
    ],
    "market_components": {
        "spot_index": True,
        "index_futures": True,
        "option_chain": True,
        "volatility_index": True
    },
    "architecture": {
        "data_layer": [
            "instrument_loader",
            "token_registry",
            "futures_discovery",
            "expiry_manager",
            "option_chain_loader",
            "websocket_manager",
            "feed_manager"
        ]
    }
}

pb = ProjectBrain()
updated = pb.update_project_brain(updates)
print(json.dumps(updated, indent=2))
