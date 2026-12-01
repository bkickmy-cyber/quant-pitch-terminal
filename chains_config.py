CHAINS = {
    "Solana": {
        "short": "SOL",
        "badge": "🟣 SOL",
        "dexscreener_id": "solana",
        "gecko_network": "solana",
        "gmgn_chain": "sol",
        "nansen_chain": "solana",
        "native_wrapped": "So11111111111111111111111111111111111111112",
        "explorer_token": "https://solscan.io/token/{ca}",
    },
    "Binance (BSC)": {
        "short": "BSC",
        "badge": "🟡 BSC",
        "dexscreener_id": "bsc",
        "gecko_network": "bsc",
        "gmgn_chain": "bsc",
        "nansen_chain": "bnb",
        "native_wrapped": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c",
        "explorer_token": "https://bscscan.com/token/{ca}",
    },
    "Robinhood Chain": {
        "short": "HOOD",
        "badge": "🟢 ROBINHOOD",
        "dexscreener_id": "robinhood",
        "gecko_network": "robinhood",
        "gmgn_chain": "robinhood",
        "nansen_chain": "robinhood",
        "native_wrapped": "",
        "explorer_token": "https://robinhoodchain.blockscout.com/token/{ca}",
    },
}

DEXSCREENER_TO_CHAIN_NAME = {v["dexscreener_id"]: k for k, v in CHAINS.items()}
