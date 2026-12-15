// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// @title Execution Index
/// @notice The published execution quality index of Arbitrum One, on chain.
///
/// @dev The contract carries a measurement, not an oracle. Every value it
///      holds was computed by the collector and published as a dated
///      snapshot before it was written here, and the snapshot's digest is
///      stored beside the numbers so that a reader can check the contract
///      against the publication it claims to carry.
///
///      Nothing changes except by a new publication, and every publication
///      keeps the one before it, so the history of the index is on chain.
///
///      The units are fixed and stated in the interface: notionals are US
///      dollars scaled by 1e4, and shortfalls are basis points scaled by
///      1e4, which is the precision the published numbers are rounded to.
contract ExecutionIndex {
    // --- The publication -----------------------------------------------------

    uint256 public publicationCount;
    mapping(uint256 => string) public publicationName;
    mapping(uint256 => string) public publicationDigest;
    mapping(uint256 => string) public publicationSource;
    mapping(uint256 => string) public publicationMethod;
    mapping(uint256 => uint64) public publicationAt;

    // --- The headline of the index ------------------------------------------

    struct Headline {
        uint64 swaps;             // headline swaps, at or above the floor
        uint64 swapsBelowFloor;   // swaps below the floor, published separately
        uint64 grossMedian;       // basis points, scaled by 1e4
        uint64 grossP90;
        uint64 grossP99;
        uint64 excessMedian;      // basis points beyond the disclosed fee
        uint64 excessP90;
        uint64 excessP99;
        uint64 protectedSharePpm; // share of headline swaps with a recoverable bound
        uint64 classifiedSharePpm;// share attributed to a registered destination
        uint64 pools;             // pools in the measurement
        uint64 floorUsdE4;        // the notional floor, USD scaled by 1e4
    }

    mapping(uint256 => Headline) public headline;

    // --- One size bucket -----------------------------------------------------

    struct Bucket {
        uint64 swaps;
        uint64 grossMedian;
        uint64 excessMedian;
        uint64 excessP90;
        uint64 excessP99;
    }

    // The five size buckets, across every pool.
    mapping(uint256 => mapping(uint8 => Bucket)) public overallBucket;

    // The five size buckets, of one pool.
    mapping(uint256 => mapping(address => mapping(uint8 => Bucket))) public poolBucket;

    // --- The pools ------------------------------------------------------------

    mapping(uint256 => mapping(address => uint32)) public feePpm;
    mapping(uint256 => mapping(address => bool)) public variableFee;
    mapping(uint256 => mapping(address => bool)) public knownPool;
    mapping(uint256 => address[]) public poolList;

    // --- The publisher --------------------------------------------------------

    address public publisher;

    event PublicationAdded(
        uint256 indexed id,
        string name,
        string digest,
        uint64 headlineSwaps
    );
    event PoolsPublished(uint256 indexed id, uint256 pools, uint256 entries);
    event OverallPublished(uint256 indexed id, uint256 entries);

    modifier onlyPublisher() {
        require(msg.sender == publisher, "not the publisher");
        _;
    }

    constructor(address publisher_) {
        require(publisher_ != address(0), "the publisher cannot be the zero address");
        publisher = publisher_;
    }

    /// @notice Open a new publication.
    /// @param name The date of the publication, for example "2026-12-15".
    /// @param digest The SHA-256 of the published summary, in hex.
    /// @param source Where the publication can be read.
    /// @param method One line: how the index is computed.
    /// @param publishedAt The time of the publication, in Unix seconds.
    function beginPublication(
        string calldata name,
        string calldata digest,
        string calldata source,
        string calldata method,
        uint64 publishedAt
    ) external onlyPublisher returns (uint256 id) {
        id = ++publicationCount;
        publicationName[id] = name;
        publicationDigest[id] = digest;
        publicationSource[id] = source;
        publicationMethod[id] = method;
        publicationAt[id] = publishedAt;
        emit PublicationAdded(id, name, digest, 0);
    }

    /// @notice Write the headline of a publication.
    /// @param id The publication.
    /// @param head Twelve numbers, in the order of the Headline struct.
    function publishHeadline(uint256 id, uint64[] calldata head) external onlyPublisher {
        require(id <= publicationCount, "the publication does not exist");
        require(head.length == 12, "the headline needs twelve numbers");

        headline[id].swaps = head[0];
        headline[id].swapsBelowFloor = head[1];
        headline[id].grossMedian = head[2];
        headline[id].grossP90 = head[3];
        headline[id].grossP99 = head[4];
        headline[id].excessMedian = head[5];
        headline[id].excessP90 = head[6];
        headline[id].excessP99 = head[7];
        headline[id].protectedSharePpm = head[8];
        headline[id].classifiedSharePpm = head[9];
        headline[id].pools = head[10];
        headline[id].floorUsdE4 = head[11];

        emit PublicationAdded(id, publicationName[id], publicationDigest[id], head[0]);
    }

    /// @notice Write the overall size bucket table of a publication.
    /// @param id The publication.
    /// @param overall Twenty five numbers: five buckets of five numbers.
    function publishOverall(uint256 id, uint64[] calldata overall) external onlyPublisher {
        require(id <= publicationCount, "the publication does not exist");
        require(overall.length == 25, "the overall table needs twenty five numbers");

        for (uint8 b = 0; b < 5; b++) {
            uint256 base = uint256(b) * 5;
            Bucket storage bucket = overallBucket[id][b];
            bucket.swaps = overall[base];
            bucket.grossMedian = overall[base + 1];
            bucket.excessMedian = overall[base + 2];
            bucket.excessP90 = overall[base + 3];
            bucket.excessP99 = overall[base + 4];
        }

        emit OverallPublished(id, overall.length);
    }

    /// @notice Write the pool table of a publication.
    /// @param id The publication the pools belong to.
    /// @param pools The pool addresses.
    /// @param fees The median observed fee of each pool, in ppm.
    /// @param variable One for a pool whose fee moves, zero otherwise.
    /// @param entries Five buckets of five numbers for each pool.
    function publishPools(
        uint256 id,
        address[] calldata pools,
        uint32[] calldata fees,
        uint8[] calldata variable,
        uint64[] calldata entries
    ) external onlyPublisher {
        require(
            pools.length == fees.length && pools.length == variable.length,
            "the pool lists have different lengths"
        );
        require(entries.length == pools.length * 25, "the table has the wrong number of entries");
        require(id <= publicationCount, "the publication does not exist");

        for (uint256 i = 0; i < pools.length; i++) {
            address poolAddress = pools[i];
            poolList[id].push(poolAddress);
            knownPool[id][poolAddress] = true;
            feePpm[id][poolAddress] = fees[i];
            variableFee[id][poolAddress] = variable[i] != 0;

            mapping(uint8 => Bucket) storage buckets = poolBucket[id][poolAddress];
            for (uint8 b = 0; b < 5; b++) {
                uint256 base = (i * 5 + uint256(b)) * 5;
                buckets[b].swaps = entries[base];
                buckets[b].grossMedian = entries[base + 1];
                buckets[b].excessMedian = entries[base + 2];
                buckets[b].excessP90 = entries[base + 3];
                buckets[b].excessP99 = entries[base + 4];
            }
        }

        emit PoolsPublished(id, pools.length, entries.length);
    }

    // --- The view ------------------------------------------------------------

    /// @notice The most recent publication.
    function latest() external view returns (uint256) {
        return publicationCount;
    }

    /// @notice The size bucket of a notional.
    /// @param notionalUsdE4 The notional, in US dollars scaled by 1e4.
    /// @return The bucket: 0 under 100, 1 from 100, 2 from 1,000,
    ///         3 from 10,000, 4 from 100,000.
    function bucketFor(uint256 notionalUsdE4) public pure returns (uint8) {
        if (notionalUsdE4 < 100 * 1e4) return 0;
        if (notionalUsdE4 < 1_000 * 1e4) return 1;
        if (notionalUsdE4 < 10_000 * 1e4) return 2;
        if (notionalUsdE4 < 100_000 * 1e4) return 3;
        return 4;
    }

    /// @notice The measured numbers of one pool and one notional.
    /// @param id The publication.
    /// @param poolAddress The pool.
    /// @param notionalUsdE4 The notional, in US dollars scaled by 1e4.
    function check(
        uint256 id,
        address poolAddress,
        uint256 notionalUsdE4
    )
        public
        view
        returns (
            bool known,
            uint8 bucketId,
            uint64 swaps,
            uint64 grossMedian,
            uint64 excessMedian,
            uint64 excessP90,
            uint64 excessP99
        )
    {
        bucketId = bucketFor(notionalUsdE4);
        known = knownPool[id][poolAddress];
        Bucket storage bucket = poolBucket[id][poolAddress][bucketId];
        return (
            known,
            bucketId,
            bucket.swaps,
            bucket.grossMedian,
            bucket.excessMedian,
            bucket.excessP90,
            bucket.excessP99
        );
    }

    /// @notice The answer the pre-trade tool gives.
    /// @dev The pool's own numbers when the bucket has observations, and
    ///      the market's numbers otherwise. The flag says which it was.
    function estimate(
        uint256 id,
        address poolAddress,
        uint256 notionalUsdE4
    )
        public
        view
        returns (
            uint64 excessBpsE4,
            uint64 grossBpsE4,
            uint64 swaps,
            bool fromPool
        )
    {
        uint8 bucketId = bucketFor(notionalUsdE4);
        Bucket storage bucket = poolBucket[id][poolAddress][bucketId];
        if (bucket.swaps > 0) {
            return (bucket.excessMedian, bucket.grossMedian, bucket.swaps, true);
        }
        Bucket storage overall = overallBucket[id][bucketId];
        return (overall.excessMedian, overall.grossMedian, overall.swaps, false);
    }
}
