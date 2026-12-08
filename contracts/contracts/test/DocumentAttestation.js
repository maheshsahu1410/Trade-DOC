const { expect } = require("chai");
const { ethers } = require("hardhat");

describe("DocumentAttestation", function () {
  it("attests hashes once", async function () {
    const [attester] = await ethers.getSigners();
    const Factory = await ethers.getContractFactory("DocumentAttestation");
    const contract = await Factory.deploy();
    await contract.waitForDeployment();

    const packId = ethers.id("pack-1");
    const docHash = ethers.id("doc");
    const resultHash = ethers.id("result");

    await expect(contract.attest(packId, docHash, resultHash))
      .to.emit(contract, "Attested");

    const record = await contract.getRecord(packId);
    expect(record.exists).to.equal(true);
    expect(record.attester).to.equal(attester.address);

    await expect(contract.attest(packId, docHash, resultHash)).to.be.revertedWithCustomError(
      contract,
      "AlreadyAttested"
    );
  });

  it("reverts on empty docHash or resultHash", async function () {
    const Factory = await ethers.getContractFactory("DocumentAttestation");
    const contract = await Factory.deploy();
    await contract.waitForDeployment();

    const packId = ethers.id("pack-empty");
    const validHash = ethers.id("valid");
    const zeroHash = ethers.ZeroHash;

    await expect(contract.attest(packId, zeroHash, validHash)).to.be.revertedWithCustomError(
      contract,
      "EmptyHash"
    );
    await expect(contract.attest(packId, validHash, zeroHash)).to.be.revertedWithCustomError(
      contract,
      "EmptyHash"
    );
  });

  it("handles ownership transfer and access control", async function () {
    const [owner, other] = await ethers.getSigners();
    const Factory = await ethers.getContractFactory("DocumentAttestation");
    const contract = await Factory.deploy();
    await contract.waitForDeployment();

    expect(await contract.owner()).to.equal(owner.address);

    await expect(
      contract.connect(other).transferOwnership(other.address)
    ).to.be.revertedWithCustomError(contract, "NotOwner");

    await contract.transferOwnership(other.address);
    expect(await contract.owner()).to.equal(other.address);
  });
});
