/*globals expect, describe, test */

const { describeFilter, readView, writeView } = require("./database-table.js");

const COLUMNS = ["id", "type", "odd:name"];

describe("The view in the address of a database table", function () {
  test("comes back as it was", function () {
    const view = {
      search: "a & b",
      sort: { column: "odd:name", direction: "desc" },
      filters: { type: ["x|y", ""], id: "1#2" },
      hidden: ["type", "id"],
    };
    expect(readView(writeView(view), COLUMNS)).toEqual(view);
  });

  test("is empty by default", function () {
    const view = readView("", COLUMNS);
    expect(view).toEqual({ search: "", sort: null, filters: {}, hidden: [] });
    expect(writeView(view)).toBe("");
  });

  test("leaves out what the table cannot show", function () {
    const filters = JSON.stringify({ gone: ["1"], id: [], type: [1], "odd:name": 3 });
    const hash = `#${new URLSearchParams({ sort: "gone:asc", hidden: "gone", filters })}`;
    expect(writeView(readView(hash, COLUMNS))).toBe("");
  });
});

test("describeFilter names the values", function () {
  expect(describeFilter("type", ["a", ""])).toBe("type: a, (empty)");
  expect(describeFilter("type", ["a", "b", "c", "d"])).toBe("type: 4 values");
  expect(describeFilter("type", "a")).toBe("type contains “a”");
});
