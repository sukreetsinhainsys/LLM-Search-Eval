const XLSX = require("xlsx");

const fs = require("fs");

exports.writeToExcel = (data) => {

    const workbook = XLSX.utils.book_new();

    const worksheet =
        XLSX.utils.json_to_sheet(data);

    XLSX.utils.book_append_sheet(

        workbook,

        worksheet,

        "Chris Automation"
    );

    if (!fs.existsSync("output")) {

        fs.mkdirSync("output");
    }

    XLSX.writeFile(

        workbook,

        "output/chris_automation_output.xlsx"
    );
};