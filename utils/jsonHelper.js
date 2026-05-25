const fs = require("fs");

exports.writeResultsToJson = (fileName, data) => {

    fs.writeFileSync(

        `output/${fileName}.json`,

        JSON.stringify(data, null, 2)
    );
};