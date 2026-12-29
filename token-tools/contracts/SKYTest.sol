// SPDX-License-Identifier: MIT
pragma solidity 0.8.30;

import {ERC20} from "@openzeppelin/contracts/token/ERC20/ERC20.sol";

/// @notice Sepolia-only, fixed-supply demonstration token. No financial value.
contract SKYTest is ERC20 {
    constructor(address recipient) ERC20("Skaycripto SKY Test", "SKY") {
        require(block.chainid == 11155111, "Sepolia only");
        _mint(recipient, 1_000_000 * 10 ** 18);
    }
}
