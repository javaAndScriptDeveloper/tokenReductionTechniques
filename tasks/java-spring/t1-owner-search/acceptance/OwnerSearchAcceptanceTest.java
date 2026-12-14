package org.springframework.samples.petclinic.customers.web;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;

import static org.hamcrest.Matchers.everyItem;
import static org.hamcrest.Matchers.hasSize;
import static org.hamcrest.Matchers.is;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/** Hidden acceptance test used by the benchmark grader. Seed data: db/hsqldb/data.sql (10 owners). */
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
class OwnerSearchAcceptanceTest {

    @Autowired
    MockMvc mvc;

    @Test
    void filtersByLastNamePrefixCaseInsensitive() throws Exception {
        mvc.perform(get("/owners/search").param("lastName", "dav"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.totalElements").value(2))
            .andExpect(jsonPath("$.content", hasSize(2)))
            .andExpect(jsonPath("$.content[*].lastName", everyItem(is("Davis"))))
            .andExpect(jsonPath("$.content[0].firstName").value("Betty"));
    }

    @Test
    void paginatesAndSorts() throws Exception {
        mvc.perform(get("/owners/search").param("page", "1").param("size", "3"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.content", hasSize(3)))
            .andExpect(jsonPath("$.page").value(1))
            .andExpect(jsonPath("$.size").value(3))
            .andExpect(jsonPath("$.totalElements").value(10))
            .andExpect(jsonPath("$.totalPages").value(4))
            .andExpect(jsonPath("$.content[0].lastName").value("Davis"))
            .andExpect(jsonPath("$.content[0].firstName").value("Harold"));
    }

    @Test
    void firstPageStartsWithAlphabeticallyFirstOwner() throws Exception {
        mvc.perform(get("/owners/search"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.size").value(20))
            .andExpect(jsonPath("$.content[0].lastName").value("Black"));
    }

    @Test
    void rejectsOutOfRangeSize() throws Exception {
        mvc.perform(get("/owners/search").param("size", "101")).andExpect(status().isBadRequest());
        mvc.perform(get("/owners/search").param("size", "0")).andExpect(status().isBadRequest());
    }

    @Test
    void existingListEndpointUnchanged() throws Exception {
        mvc.perform(get("/owners"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$", hasSize(10)));
    }
}
