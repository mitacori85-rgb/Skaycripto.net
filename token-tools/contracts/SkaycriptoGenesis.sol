// SPDX-License-Identifier: MIT
pragma solidity 0.8.30;

import {ERC721} from "@openzeppelin/contracts/token/ERC721/ERC721.sol";
import {Base64} from "@openzeppelin/contracts/utils/Base64.sol";

/// @notice One edition per deployment; Sepolia-only experimental NFT.
contract SkaycriptoGenesis is ERC721 {
    uint256 public constant GENESIS_ID = 1;
    constructor(address recipient) ERC721("Skaycripto Genesis Test", "SKAYNFT") {
        require(block.chainid == 11155111, "Sepolia only");
        _safeMint(recipient, GENESIS_ID);
    }

    function tokenURI(uint256 tokenId) public view override returns (string memory) {
        _requireOwned(tokenId);
        string memory svg = "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 720 720\" role=\"img\" aria-label=\"Skaycripto Genesis 001, a mint-green shield with circuit motifs on a dark navy background\">\n  <defs>\n    <linearGradient id=\"bg\" x2=\"1\" y2=\"1\"><stop stop-color=\"#081423\"/><stop offset=\"1\" stop-color=\"#102b36\"/></linearGradient>\n    <linearGradient id=\"metal\" x2=\"0.8\" y2=\"1\"><stop stop-color=\"#d5fff1\"/><stop offset=\".48\" stop-color=\"#54edb4\"/><stop offset=\"1\" stop-color=\"#168b85\"/></linearGradient>\n    <pattern id=\"grid\" width=\"40\" height=\"40\" patternUnits=\"userSpaceOnUse\"><path d=\"M40 0H0V40\" fill=\"none\" stroke=\"#78dcb5\" stroke-opacity=\".09\"/></pattern>\n  </defs>\n  <rect width=\"720\" height=\"720\" fill=\"url(#bg)\"/>\n  <rect width=\"720\" height=\"720\" fill=\"url(#grid)\"/>\n  <rect x=\"24\" y=\"24\" width=\"672\" height=\"672\" rx=\"22\" fill=\"none\" stroke=\"#72e9c5\" stroke-opacity=\".5\"/>\n  <g fill=\"none\" stroke=\"#57e7b3\" stroke-opacity=\".58\" stroke-width=\"2\">\n    <path d=\"M44 180H120L180 240H236M44 310H145L198 363H242M44 499H134L202 431H245M676 180H600L540 240H484M676 310H575L522 363H478M676 499H586L518 431H475\"/>\n    <path d=\"M180 240V176L204 152M540 240V176L516 152M198 363V472L175 495M522 363V472L545 495\"/>\n    <circle cx=\"204\" cy=\"152\" r=\"5\"/><circle cx=\"516\" cy=\"152\" r=\"5\"/><circle cx=\"175\" cy=\"495\" r=\"5\"/><circle cx=\"545\" cy=\"495\" r=\"5\"/>\n    <circle cx=\"360\" cy=\"330\" r=\"210\" stroke-dasharray=\"2 13\"/><circle cx=\"360\" cy=\"330\" r=\"187\" stroke-opacity=\".27\"/>\n  </g>\n  <g fill=\"#93f9d5\" font-family=\"monospace\" font-size=\"16\" letter-spacing=\"3\"><text x=\"48\" y=\"64\">SKAYCRIPTO</text><text x=\"672\" y=\"64\" text-anchor=\"end\">001 / 001</text></g>\n  <path d=\"M360 148L510 213V335C510 429 434 495 360 526 286 495 210 429 210 335V213Z\" fill=\"#073328\" stroke=\"#3ed5b1\" stroke-width=\"2\"/>\n  <path d=\"M360 170L489 226V335C489 411 430 469 360 501 290 469 231 411 231 335V226Z\" fill=\"none\" stroke=\"url(#metal)\" stroke-width=\"6\"/>\n  <path d=\"M360 188L474 238V335C474 403 420 458 360 481 300 458 246 403 246 335V238Z\" fill=\"#0b202d\"/>\n  <path d=\"M419 258L353 233 295 288V337L362 368 362 405 313 390 296 414 371 437 427 386V340L358 308V278L403 295Z\" fill=\"url(#metal)\"/>\n  <path d=\"M360 233V278M360 405V437\" stroke=\"#e2fff3\" stroke-opacity=\".65\" stroke-width=\"2\"/>\n  <path d=\"M48 559H672\" stroke=\"#67eabe\" stroke-opacity=\".5\"/>\n  <text x=\"48\" y=\"608\" fill=\"#d9fff2\" font-family=\"sans-serif\" font-size=\"43\" font-weight=\"bold\" letter-spacing=\"5\">GENESIS</text>\n  <text x=\"672\" y=\"608\" fill=\"#67eabe\" font-family=\"monospace\" font-size=\"36\" text-anchor=\"end\">#001</text>\n  <text x=\"48\" y=\"650\" fill=\"#91bcb9\" font-family=\"monospace\" font-size=\"15\" letter-spacing=\"2\">ETHEREUM / SEPOLIA / TEST ONLY</text>\n</svg>\n";
        bytes memory metadata = abi.encodePacked(
            '{"name":"Skaycripto Genesis #001","description":"Original shield artwork. Experimental Sepolia NFT; no financial value and no quantum-resistance claim.","image":"data:image/svg+xml;base64,',
            Base64.encode(bytes(svg)),
            '","attributes":[{"trait_type":"Edition","value":"1 of 1 per contract"},{"trait_type":"Network","value":"Sepolia"},{"trait_type":"Purpose","value":"Test only"}]}'
        );
        return string.concat("data:application/json;base64,", Base64.encode(metadata));
    }
}
